import logging
import os
import random
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox
import webbrowser

import camera_engine
import customtkinter as ctk
import cv2
import numpy as np
import qrcode
from PIL import Image, ImageOps, ImageTk

from background_engine import (
    BackgroundAsset,
    load_available_backgrounds,
    load_background_bgr,
)
from camera_engine import (
    MOTION_MAX_HEIGHT,
    MOTION_MAX_WIDTH,
    POSE_CHALLENGES,
    PRE_ROLL_FRAMES,
    _beep,
    _shrink_motion_frame,
    configure_camera,
    list_available_cameras,
    overlay_png,
)
from filter_engine import FILTER_COUNT, FILTER_NAMES, apply_filter, get_filter_name
from together_server import (
    TogetherRoom,
    TogetherServer,
)
from tunnel_manager import TunnelManager, get_local_ip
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
    CYAN,
    FG_MUTED,
    FG_SOFT,
    FG_TEXT,
    GREEN,
    GREEN_HOVER,
    ORANGE,
    TearFreeScrollFrame,
    bind_smooth_scroll,
)

# Lock global untuk mencegah bentrok DirectShow saat Room lama melepas kamera
# bersamaan dengan Room baru membuka kamera.
_CAMERA_ACCESS_LOCK = threading.Lock()
_CACHED_CAMERAS: list[str] | None = None

# Palet Midnight Studio (selaras 1:1 dengan Solo Studio di desktop_ui/tokens.css)
_ST_DEEP = "#060E1F"
_ST_BASE = "#081226"
_ST_PANEL = "#0B1933"
_ST_CARD = "#0E1D3A"
_ST_STAGE = "#050B16"
_ST_INPUT = "#081226"
_ST_SURF = "#13264C"
_ST_SURF_HOVER = "#1E3A72"
_ST_BORDER = "#1F355C"
_ST_BORDER_SUB = "#162849"
_ST_SKY = "#38BDF8"
_ST_BLUE = "#2563EB"
_ST_BLUE_HOVER = "#3B82F6"
_ST_EMERALD = "#10B981"
_ST_EMERALD_HOVER = "#34D399"
_ST_EMERALD_TXT = "#032219"
_ST_ROSE = "#F43F5E"
_ST_ROSE_HOVER = "#FB7185"
_ST_ROSE_IDLE = "#231527"
_ST_ROSE_BORDER = "#4E233A"
_ST_ROSE_MUTED = "#B77586"
_ST_AMBER = "#F59E0B"
_ST_TXT = "#F8FAFC"
_ST_TXT_SEC = "#CBD5E1"
_ST_TXT_MUTED = "#8FA3C4"
_ST_TXT_DIM = "#64748B"


class TogetherRoomPage(ctk.CTkFrame):
    """
    Halaman Play Together Room untuk Host (desktop app.py):
    - Kiri: 1 frame live split-2 (Host Kiri | Guest Kanan) dengan countdown sinkron
    - Kanan: Panel terpisah berisi Link Internet + QR, Preview Template, dan Kontrol Sesi
    """

    def __init__(
        self,
        parent,
        template_data: dict,
        on_back=None,
        on_session_complete=None,
    ):
        super().__init__(parent, fg_color=_ST_DEEP)
        self.template_data = template_data
        self.on_back = on_back
        self.on_session_complete = on_session_complete

        self.photo_count = max(
            1,
            int(template_data.get("photo_count", len(template_data.get("layout", [])) or 1)),
        )
        self.timer_var = ctk.StringVar(value="5")
        self.link_var = ctk.StringVar(value="Menyiapkan link internet...")
        self.current_filter = 0

        # State opsional penghapus background (default OFF = mode Split-2 klasik)
        self.bg_removal_var = ctk.BooleanVar(value=False)
        self.bg_choice_var = ctk.StringVar(value="")
        self._backgrounds: list[BackgroundAsset] = load_available_backgrounds()
        self._custom_backgrounds: list[BackgroundAsset] = []
        self._bg_map: dict[str, BackgroundAsset] = {}
        self._selected_bg_bgr: np.ndarray | None = None
        self._bg_thumb_ref = None

        self._destroyed = False
        self._capturing = False
        self._capture_cancel = threading.Event()
        self._cam_stop = threading.Event()
        self._cam_thread = None
        self._cam_lock = threading.Lock()
        self._latest_host_frame: np.ndarray | None = None
        self._latest_host_preview: np.ndarray | None = None
        self._host_frame_seq: int = 0
        self._last_render_key = None
        self._host_cam_status = "Menghubungkan kamera..."

        # Overlay state untuk live canvas
        self._countdown_text: str | None = None
        self._countdown_take_text: str | None = None
        self._flash_until: float = 0.0
        self._take_preview_frame: np.ndarray | None = None
        self._take_preview_until: float = 0.0
        self._completed_takes: int = 0
        self._active_take: int = 0

        # Challenge Pose (sama seperti mode solo, tapi dipakai Host & Guest sekaligus)
        self.challenge_var = ctk.BooleanVar(value=False)
        self._used_poses: list[str] = []
        self._current_pose: dict | None = None
        self._pose_screen_until: float = 0.0
        self._pose_img_cache: dict = {}

        self._render_after = None
        self._scroll_pause_until: float = 0.0
        self._canvas_img_ref = None
        self._qr_img_ref = None
        self._tpl_img_ref = None
        self._take_dot_widgets = []
        self._quick_filter_btns: list[ctk.CTkButton] = []
        self.on_edit_photo_click = None

        # Inisialisasi room, server lokal, dan tunnel internet HTTPS
        self.room = TogetherRoom(template_data, timer_seconds=5)
        self.room.on_guest_change = self._on_guest_change_threadsafe
        self.room.on_transport_change = self._on_transport_change_threadsafe
        self.server = TogetherServer(self.room)
        self.port = self.server.start()
        self.tunnel = TunnelManager(self.port)
        self._active_share_url = self.server.local_url()

        self._build_ui()
        self.bind("<Destroy>", self._on_widget_destroy, add="+")
        self._start_camera()
        self._start_tunnel()
        self._schedule_render()

    # ── UI Builders ────────────────────────────────────────────────

    def _build_ui(self):
        self.grid_rowconfigure(0, weight=0)
        self.grid_rowconfigure(1, weight=1)
        self.grid_rowconfigure(2, weight=0)
        self.grid_columnconfigure(0, weight=1)
        self.grid_columnconfigure(1, weight=0, minsize=394)

        self._build_header()
        self._build_stage()
        self._build_sidebar()
        self._build_statusbar()

    def _build_header(self):
        header = ctk.CTkFrame(self, fg_color=_ST_BASE, corner_radius=0, height=58)
        header.grid(row=0, column=0, columnspan=2, sticky="ew")
        header.grid_propagate(False)
        header.grid_rowconfigure(0, weight=1)
        header.grid_rowconfigure(1, weight=0)
        header.grid_columnconfigure(1, weight=1)

        left_box = ctk.CTkFrame(header, fg_color="transparent")
        left_box.grid(row=0, column=0, padx=(18, 12), pady=10, sticky="w")

        self.back_btn = ctk.CTkButton(
            left_box,
            text="‹  Kembali",
            command=self._handle_back,
            width=106,
            height=34,
            corner_radius=17,
            fg_color=_ST_SURF,
            hover_color=_ST_SURF_HOVER,
            border_width=1,
            border_color=_ST_BORDER,
            text_color=_ST_TXT,
            font=("Segoe UI", 12, "bold"),
        )
        self.back_btn.pack(side="left")

        ctk.CTkFrame(left_box, fg_color=_ST_BORDER, width=1, height=22, corner_radius=0).pack(
            side="left", padx=(14, 14)
        )

        ctk.CTkLabel(
            left_box,
            text="Play Together",
            font=("Segoe UI", 17, "bold"),
            text_color=_ST_TXT,
        ).pack(side="left")

        room_tag = ctk.CTkFrame(
            left_box,
            fg_color="#0E2448",
            border_width=1,
            border_color="#234C8A",
            corner_radius=12,
        )
        room_tag.pack(side="left", padx=(10, 0))
        ctk.CTkLabel(
            room_tag,
            text=f"ROOM #{self.room.room_id}",
            font=("Segoe UI", 10, "bold"),
            text_color=_ST_SKY,
        ).pack(padx=10, pady=3)

        right_box = ctk.CTkFrame(header, fg_color="transparent")
        right_box.grid(row=0, column=2, padx=18, pady=10, sticky="e")

        self.guest_badge_frame = ctk.CTkFrame(
            right_box,
            fg_color=_ST_CARD,
            border_width=1,
            border_color=_ST_BORDER,
            corner_radius=15,
        )
        self.guest_badge_frame.pack(side="left", padx=(0, 14))

        self._guest_dot = ctk.CTkFrame(
            self.guest_badge_frame,
            width=8,
            height=8,
            corner_radius=4,
            fg_color=_ST_AMBER,
        )
        self._guest_dot.pack(side="left", padx=(11, 6), pady=10)

        self.guest_badge = ctk.CTkLabel(
            self.guest_badge_frame,
            text="Menunggu Guest...",
            font=("Segoe UI", 11, "bold"),
            text_color=_ST_AMBER,
        )
        self.guest_badge.pack(side="left", padx=(0, 12), pady=5)

        ctk.CTkLabel(
            right_box,
            text="Perangkat Kamera",
            font=("Segoe UI", 11),
            text_color=_ST_TXT_MUTED,
        ).pack(side="left", padx=(0, 8))

        cameras = list(_CACHED_CAMERAS) if _CACHED_CAMERAS else ["Camera 0"]
        self.camera_var = ctk.StringVar(value=cameras[0])
        self.camera_combo = ctk.CTkComboBox(
            right_box,
            variable=self.camera_var,
            values=cameras,
            command=lambda _v: self._restart_camera(),
            state="readonly",
            width=142,
            height=34,
            corner_radius=10,
            fg_color=_ST_INPUT,
            border_width=1,
            border_color=_ST_BORDER,
            button_color=_ST_BLUE,
            button_hover_color=_ST_BLUE_HOVER,
            dropdown_fg_color=_ST_CARD,
            dropdown_hover_color=_ST_SURF_HOVER,
            text_color=_ST_TXT,
            font=("Segoe UI", 11, "bold"),
        )
        self.camera_combo.pack(side="left")

        # Garis pemisah tipis biru di bawah header
        ctk.CTkFrame(header, fg_color=_ST_BORDER_SUB, height=1, corner_radius=0).grid(
            row=1, column=0, columnspan=3, sticky="ew"
        )

    def _build_stage(self):
        stage_outer = ctk.CTkFrame(self, fg_color=_ST_DEEP, corner_radius=0)
        stage_outer.grid(row=1, column=0, sticky="nsew", padx=(16, 10), pady=14)
        stage_outer.grid_rowconfigure(0, weight=1)
        stage_outer.grid_columnconfigure(0, weight=1)

        # Kartu panggung kamera bergaya Solo Studio (viewport + bar filter cepat di bawah)
        stage_wrap = ctk.CTkFrame(
            stage_outer,
            fg_color="#09142A",
            corner_radius=16,
            border_width=1,
            border_color=_ST_BORDER,
        )
        stage_wrap.grid(row=0, column=0, sticky="nsew")
        stage_wrap.grid_rowconfigure(0, weight=0)
        stage_wrap.grid_rowconfigure(1, weight=1)
        stage_wrap.grid_rowconfigure(2, weight=0)
        stage_wrap.grid_columnconfigure(0, weight=1)
        self.stage_wrap = stage_wrap

        top_bar = ctk.CTkFrame(stage_wrap, fg_color="transparent")
        top_bar.grid(row=0, column=0, sticky="ew", padx=16, pady=(11, 6))

        self.stage_title_lbl = ctk.CTkLabel(
            top_bar,
            text=(
                "1 Frame Split-2  ·  Atas: Host (Kamu)  |  Bawah: Guest (Teman)"
                if self.room.split_vertical
                else "1 Frame Split-2  ·  Kiri: Host (Kamu)  |  Kanan: Guest (Teman)"
            ),
            font=("Segoe UI", 11, "bold"),
            text_color=_ST_TXT_MUTED,
        )
        self.stage_title_lbl.pack(side="left")

        hint_chip = ctk.CTkFrame(
            top_bar,
            fg_color=_ST_BASE,
            border_width=1,
            border_color=_ST_BORDER_SUB,
            corner_radius=10,
        )
        hint_chip.pack(side="right")
        self.stage_hint = ctk.CTkLabel(
            hint_chip,
            text=f"0 / {self.photo_count} Take",
            font=("Segoe UI", 10, "bold"),
            text_color=_ST_SKY,
        )
        self.stage_hint.pack(padx=10, pady=3)

        self.stage_canvas = tk.Canvas(
            stage_wrap,
            bg=_ST_STAGE,
            highlightthickness=0,
            bd=0,
        )
        self.stage_canvas.grid(row=1, column=0, sticky="nsew", padx=12, pady=(2, 10))

        # Quick Filter Bar di bawah panggung kamera (identik dengan Solo Studio)
        filter_bar_wrap = ctk.CTkFrame(stage_wrap, fg_color="transparent")
        filter_bar_wrap.grid(row=2, column=0, sticky="ew", padx=2, pady=(0, 2))
        ctk.CTkFrame(filter_bar_wrap, fg_color=_ST_BORDER_SUB, height=1, corner_radius=0).pack(
            fill="x", padx=10
        )

        filter_bar = ctk.CTkFrame(filter_bar_wrap, fg_color="transparent")
        filter_bar.pack(fill="x", padx=14, pady=(8, 10))

        filter_left = ctk.CTkFrame(filter_bar, fg_color="transparent")
        filter_left.pack(side="left")
        ctk.CTkLabel(
            filter_left,
            text="Filter aktif",
            font=("Segoe UI", 11),
            text_color=_ST_TXT_MUTED,
        ).pack(side="left", padx=(0, 6))
        self.filter_active_lbl = ctk.CTkLabel(
            filter_left,
            text=get_filter_name(self.current_filter),
            font=("Segoe UI", 11, "bold"),
            text_color=_ST_SKY,
        )
        self.filter_active_lbl.pack(side="left")

        pills_wrap = ctk.CTkFrame(filter_bar, fg_color="transparent")
        pills_wrap.pack(side="right")
        self._quick_filter_btns = []
        for idx, raw_name in enumerate(FILTER_NAMES):
            label = raw_name.capitalize()
            btn = ctk.CTkButton(
                pills_wrap,
                text=label,
                command=lambda i=idx: self._select_filter(i),
                width=74,
                height=28,
                corner_radius=14,
                border_width=1,
                font=("Segoe UI", 11, "bold"),
            )
            btn.pack(side="left", padx=(6, 0))
            self._quick_filter_btns.append(btn)
        self._sync_filter_pills()

    def _build_statusbar(self):
        bar = ctk.CTkFrame(self, fg_color=_ST_DEEP, corner_radius=0, height=34)
        bar.grid(row=2, column=0, columnspan=2, sticky="ew")
        bar.grid_propagate(False)
        bar.grid_rowconfigure(0, weight=0)
        bar.grid_rowconfigure(1, weight=1)
        bar.grid_columnconfigure(0, weight=1)

        ctk.CTkFrame(bar, fg_color=_ST_BORDER_SUB, height=1, corner_radius=0).grid(
            row=0, column=0, sticky="ew"
        )
        inner = ctk.CTkFrame(bar, fg_color="transparent")
        inner.grid(row=1, column=0, sticky="ew", padx=18)

        ctk.CTkLabel(
            inner,
            text="FotoSkuy Play Together  ·  Simpan otomatis  ·  Unduh instan via QR",
            font=("Segoe UI", 11),
            text_color=_ST_TXT_DIM,
        ).pack(side="left")

        right_status = ctk.CTkFrame(inner, fg_color="transparent")
        right_status.pack(side="right")
        self._bottom_status_dot = ctk.CTkFrame(
            right_status,
            width=7,
            height=7,
            corner_radius=4,
            fg_color=_ST_EMERALD,
        )
        self._bottom_status_dot.pack(side="left", padx=(0, 6))
        self._bottom_status_lbl = ctk.CTkLabel(
            right_status,
            text="Siap",
            font=("Segoe UI", 11, "bold"),
            text_color=_ST_TXT_SEC,
        )
        self._bottom_status_lbl.pack(side="left")

    def _set_bottom_status(self, text: str, dot_color: str = _ST_EMERALD):
        if self._destroyed:
            return
        try:
            if hasattr(self, "_bottom_status_lbl") and self._bottom_status_lbl.winfo_exists():
                self._bottom_status_lbl.configure(text=text)
            if hasattr(self, "_bottom_status_dot") and self._bottom_status_dot.winfo_exists():
                self._bottom_status_dot.configure(fg_color=dot_color)
        except tk.TclError:
            pass

    def _build_sidebar(self):
        self.sidebar_host = ctk.CTkFrame(
            self,
            fg_color=_ST_PANEL,
            corner_radius=16,
            border_width=1,
            border_color=_ST_BORDER,
            width=378,
        )
        self.sidebar_host.grid(row=1, column=1, sticky="nsew", padx=(0, 16), pady=14)
        self.sidebar_host.grid_propagate(False)

        sidebar_scroll = TearFreeScrollFrame(
            self.sidebar_host,
            fg_color=_ST_PANEL,
            scrollbar_fg_color=_ST_PANEL,
            scrollbar_button_color=_ST_BORDER,
            scrollbar_button_hover_color=_ST_BLUE,
            on_scroll=self._on_sidebar_scroll,
        )
        sidebar_scroll.pack(fill="both", expand=True, padx=4, pady=6)
        bind_smooth_scroll(sidebar_scroll, orientation="vertical", speed=1.15)
        self.default_sidebar = sidebar_scroll
        sidebar = sidebar_scroll.content

        # ── Kartu 1: Undang Teman (Link Room + QR Compact) ──
        link_card = ctk.CTkFrame(
            sidebar,
            fg_color=_ST_CARD,
            corner_radius=14,
            border_width=1,
            border_color=_ST_BORDER_SUB,
        )
        link_card.pack(fill="x", padx=8, pady=(4, 10))

        link_head = ctk.CTkFrame(link_card, fg_color="transparent")
        link_head.pack(fill="x", padx=12, pady=(11, 4))
        ctk.CTkLabel(
            link_head,
            text="UNDANG TEMAN",
            font=("Segoe UI", 10, "bold"),
            text_color=_ST_SKY,
        ).pack(side="left")

        self.tunnel_status_lbl = ctk.CTkLabel(
            link_card,
            text="Menyiapkan link internet (HTTPS)...",
            font=("Segoe UI", 11),
            text_color=_ST_AMBER,
            wraplength=316,
            justify="left",
        )
        self.tunnel_status_lbl.pack(anchor="w", padx=12, pady=(0, 7))

        self.link_entry = ctk.CTkEntry(
            link_card,
            textvariable=self.link_var,
            state="readonly",
            height=34,
            corner_radius=10,
            fg_color=_ST_INPUT,
            border_width=1,
            border_color=_ST_BORDER,
            text_color=_ST_TXT_SEC,
            font=("Consolas", 10),
        )
        self.link_entry.pack(fill="x", padx=12, pady=(0, 8))

        link_btn_row = ctk.CTkFrame(link_card, fg_color="transparent")
        link_btn_row.pack(fill="x", padx=12, pady=(0, 10))

        self.copy_btn = ctk.CTkButton(
            link_btn_row,
            text="Salin Link",
            command=self._copy_link,
            height=34,
            corner_radius=10,
            fg_color=_ST_BLUE,
            hover_color=_ST_BLUE_HOVER,
            text_color=_ST_TXT,
            font=("Segoe UI", 11, "bold"),
        )
        self.copy_btn.pack(side="left", fill="x", expand=True, padx=(0, 6))

        self.retry_tunnel_btn = ctk.CTkButton(
            link_btn_row,
            text="Ulang",
            command=self._start_tunnel,
            width=66,
            height=34,
            corner_radius=10,
            fg_color=_ST_SURF,
            hover_color=_ST_SURF_HOVER,
            border_width=1,
            border_color=_ST_BORDER,
            text_color=_ST_TXT_SEC,
            font=("Segoe UI", 11, "bold"),
        )
        self.retry_tunnel_btn.pack(side="left", padx=(0, 6))

        self.open_local_btn = ctk.CTkButton(
            link_btn_row,
            text="Tes",
            command=self._open_in_browser,
            width=54,
            height=34,
            corner_radius=10,
            fg_color=_ST_SURF,
            hover_color=_ST_SURF_HOVER,
            border_width=1,
            border_color=_ST_BORDER,
            text_color=_ST_TXT_SEC,
            font=("Segoe UI", 11, "bold"),
        )
        self.open_local_btn.pack(side="left")

        # Baris QR kompak berdampingan dengan panduan singkat (hemat ruang vertikal)
        qr_row = ctk.CTkFrame(
            link_card,
            fg_color=_ST_INPUT,
            corner_radius=12,
            border_width=1,
            border_color=_ST_BORDER_SUB,
        )
        qr_row.pack(fill="x", padx=12, pady=(0, 12))

        self.qr_label = ctk.CTkLabel(
            qr_row,
            text="Membuat QR...",
            width=122,
            height=122,
            font=("Segoe UI", 10),
            text_color=_ST_TXT_MUTED,
        )
        self.qr_label.pack(side="left", padx=(10, 10), pady=10)

        qr_info = ctk.CTkFrame(qr_row, fg_color="transparent")
        qr_info.pack(side="left", fill="both", expand=True, padx=(0, 10), pady=10)
        ctk.CTkLabel(
            qr_info,
            text="Scan dari HP Teman",
            font=("Segoe UI", 12, "bold"),
            text_color=_ST_TXT,
            anchor="w",
        ).pack(anchor="w")
        ctk.CTkLabel(
            qr_info,
            text="Buka kamera HP dan scan QR ini atau tempel link di browser untuk bergabung ke room.",
            font=("Segoe UI", 10),
            text_color=_ST_TXT_MUTED,
            wraplength=172,
            justify="left",
        ).pack(anchor="w", pady=(4, 8))
        ctk.CTkLabel(
            qr_info,
            text=f"Kode Room: {self.room.room_id}",
            font=("Consolas", 11, "bold"),
            text_color=_ST_SKY,
            anchor="w",
        ).pack(anchor="w")

        # ── Kartu 2: Template Terpilih (Selaras Solo Studio) ──
        tpl_card = ctk.CTkFrame(
            sidebar,
            fg_color=_ST_CARD,
            corner_radius=14,
            border_width=1,
            border_color=_ST_BORDER_SUB,
        )
        tpl_card.pack(fill="x", padx=8, pady=(0, 10))

        ctk.CTkLabel(
            tpl_card,
            text="TEMPLATE TERPILIH",
            font=("Segoe UI", 10, "bold"),
            text_color=_ST_SKY,
        ).pack(anchor="w", padx=12, pady=(11, 6))

        tpl_body = ctk.CTkFrame(tpl_card, fg_color="transparent")
        tpl_body.pack(fill="x", padx=12, pady=(0, 12))

        thumb_path = self.template_data.get("thumbnail_path") or self.template_data.get("overlay_full_path")
        if thumb_path and os.path.exists(thumb_path):
            try:
                with Image.open(thumb_path) as im:
                    thumb = im.copy()
                    thumb.thumbnail((74, 98), Image.LANCZOS)
                self._tpl_img_ref = ctk.CTkImage(light_image=thumb, dark_image=thumb, size=thumb.size)
                thumb_box = ctk.CTkFrame(
                    tpl_body,
                    fg_color=_ST_INPUT,
                    border_width=1,
                    border_color=_ST_BORDER_SUB,
                    corner_radius=10,
                )
                thumb_box.pack(side="left", padx=(0, 12))
                ctk.CTkLabel(thumb_box, text="", image=self._tpl_img_ref).pack(padx=5, pady=5)
            except Exception:
                pass

        tpl_meta = ctk.CTkFrame(tpl_body, fg_color="transparent")
        tpl_meta.pack(side="left", fill="both", expand=True)

        ctk.CTkLabel(
            tpl_meta,
            text=self.template_data.get("name", "Template"),
            font=("Segoe UI", 14, "bold"),
            text_color=_ST_TXT,
            anchor="w",
            wraplength=200,
            justify="left",
        ).pack(anchor="w")

        self.tpl_mode_lbl = ctk.CTkLabel(
            tpl_meta,
            text=f"Jumlah jepretan: {self.photo_count} kali\nMode: 1 Frame Split-2",
            font=("Segoe UI", 11),
            text_color=_ST_TXT_MUTED,
            justify="left",
        )
        self.tpl_mode_lbl.pack(anchor="w", pady=(3, 8))

        dots_row = ctk.CTkFrame(tpl_meta, fg_color="transparent")
        dots_row.pack(anchor="w")
        for idx in range(1, self.photo_count + 1):
            dot = ctk.CTkLabel(
                dots_row,
                text=str(idx),
                width=28,
                height=28,
                corner_radius=14,
                fg_color=_ST_SURF,
                text_color=_ST_TXT_MUTED,
                font=("Segoe UI", 11, "bold"),
            )
            dot.pack(side="left", padx=(0, 6))
            self._take_dot_widgets.append(dot)

        # ── Kartu 3: Background Bersama (1 Tempat) ──
        self.bg_card = ctk.CTkFrame(
            sidebar,
            fg_color=_ST_CARD,
            corner_radius=14,
            border_width=1,
            border_color=_ST_BORDER_SUB,
        )
        self.bg_card.pack(fill="x", padx=8, pady=(0, 10))
        bg_card = self.bg_card

        ctk.CTkLabel(
            bg_card,
            text="BACKGROUND BERSAMA",
            font=("Segoe UI", 10, "bold"),
            text_color=_ST_SKY,
        ).pack(anchor="w", padx=12, pady=(11, 5))

        self.bg_switch = ctk.CTkSwitch(
            bg_card,
            text="Hilangkan Background (1 Tempat)",
            variable=self.bg_removal_var,
            command=self._on_bg_toggle,
            onvalue=True,
            offvalue=False,
            progress_color=_ST_BLUE,
            button_color=_ST_TXT,
            button_hover_color="#FFFFFF",
            font=("Segoe UI", 12, "bold"),
            text_color=_ST_TXT,
        )
        self.bg_switch.pack(anchor="w", padx=12, pady=(2, 11))

        if not self.room.segmenter.available:
            self.bg_switch.configure(state="disabled")
            ctk.CTkLabel(
                bg_card,
                text="Model AI penghapus background tidak ditemukan di folder models/.",
                font=("Segoe UI", 10),
                text_color=_ST_AMBER,
                wraplength=316,
                justify="left",
            ).pack(anchor="w", padx=12, pady=(0, 10))

        self.bg_picker_frame = ctk.CTkFrame(bg_card, fg_color="transparent")
        # Hanya ditampilkan saat switch Hilangkan Background diaktifkan

        ctk.CTkLabel(
            self.bg_picker_frame,
            text="Pilih Background",
            font=("Segoe UI", 11),
            text_color=_ST_TXT_MUTED,
        ).pack(anchor="w", pady=(0, 4))

        self.bg_combo = ctk.CTkComboBox(
            self.bg_picker_frame,
            variable=self.bg_choice_var,
            values=[],
            command=self._on_bg_selected,
            state="readonly",
            height=34,
            corner_radius=10,
            fg_color=_ST_INPUT,
            border_width=1,
            border_color=_ST_BORDER,
            button_color=_ST_BLUE,
            button_hover_color=_ST_BLUE_HOVER,
            dropdown_fg_color=_ST_CARD,
            dropdown_hover_color=_ST_SURF_HOVER,
            text_color=_ST_TXT,
            font=("Segoe UI", 11),
        )
        self.bg_combo.pack(fill="x", pady=(0, 8))

        bg_preview_row = ctk.CTkFrame(self.bg_picker_frame, fg_color="transparent")
        bg_preview_row.pack(fill="x", pady=(0, 6))

        self.bg_thumb_lbl = ctk.CTkLabel(
            bg_preview_row,
            text="Preview",
            width=126,
            height=74,
            corner_radius=10,
            fg_color=_ST_INPUT,
            text_color=_ST_TXT_MUTED,
            font=("Segoe UI", 10),
        )
        self.bg_thumb_lbl.pack(side="left", padx=(0, 10))

        bg_btn_col = ctk.CTkFrame(bg_preview_row, fg_color="transparent")
        bg_btn_col.pack(side="left", fill="both", expand=True)

        self.bg_browse_btn = ctk.CTkButton(
            bg_btn_col,
            text="Pilih Gambar...",
            command=self._pick_custom_background,
            height=34,
            corner_radius=10,
            fg_color=_ST_SURF,
            hover_color=_ST_SURF_HOVER,
            border_width=1,
            border_color=_ST_BORDER,
            text_color=_ST_TXT_SEC,
            font=("Segoe UI", 11, "bold"),
        )
        self.bg_browse_btn.pack(fill="x", pady=(0, 6))

        self.bg_refresh_btn = ctk.CTkButton(
            bg_btn_col,
            text="Muat Ulang Folder",
            command=self._reload_backgrounds,
            height=34,
            corner_radius=10,
            fg_color=_ST_SURF,
            hover_color=_ST_SURF_HOVER,
            border_width=1,
            border_color=_ST_BORDER,
            text_color=_ST_TXT_SEC,
            font=("Segoe UI", 11, "bold"),
        )
        self.bg_refresh_btn.pack(fill="x")

        ctk.CTkLabel(
            self.bg_picker_frame,
            text="Tambahkan foto latar di assets/backgrounds/ lalu klik Muat Ulang, atau pilih gambar sendiri.",
            font=("Segoe UI", 10),
            text_color=_ST_TXT_DIM,
            wraplength=316,
            justify="left",
        ).pack(anchor="w", pady=(2, 0))

        self._populate_bg_choices()

        # ── Kartu 4: Pengaturan & Kontrol Sesi (Selaras Solo Studio) ──
        ctrl_card = ctk.CTkFrame(
            sidebar,
            fg_color=_ST_CARD,
            corner_radius=14,
            border_width=1,
            border_color=_ST_BORDER_SUB,
        )
        ctrl_card.pack(fill="x", padx=8, pady=(0, 12))

        ctk.CTkLabel(
            ctrl_card,
            text="PENGATURAN SESI",
            font=("Segoe UI", 10, "bold"),
            text_color=_ST_SKY,
        ).pack(anchor="w", padx=12, pady=(11, 6))

        timer_head = ctk.CTkFrame(ctrl_card, fg_color="transparent")
        timer_head.pack(fill="x", padx=12, pady=(0, 6))
        ctk.CTkLabel(
            timer_head,
            text="Timer hitung mundur",
            font=("Segoe UI", 11, "bold"),
            text_color=_ST_TXT_SEC,
        ).pack(side="left")
        ctk.CTkLabel(
            timer_head,
            text="2–10 detik",
            font=("Segoe UI", 10),
            text_color=_ST_TXT_DIM,
        ).pack(side="right")

        # Chip preset timer cepat (3s / 5s / 8s) seperti Solo Studio
        preset_row = ctk.CTkFrame(ctrl_card, fg_color="transparent")
        preset_row.pack(fill="x", padx=12, pady=(0, 8))
        self._timer_preset_btns = {}

        def _sync_tog_presets(*_args):
            cur = str(self.timer_var.get()).strip()
            for v_str, pbtn in self._timer_preset_btns.items():
                active = cur == v_str
                try:
                    pbtn.configure(
                        fg_color=_ST_BLUE if active else _ST_SURF,
                        hover_color=_ST_BLUE_HOVER if active else _ST_SURF_HOVER,
                        border_color="#60A5FA" if active else _ST_BORDER_SUB,
                        text_color=_ST_TXT if active else _ST_TXT_MUTED,
                    )
                except tk.TclError:
                    pass

        for idx_p, val_s in enumerate(("3", "5", "8")):
            pbtn = ctk.CTkButton(
                preset_row,
                text=f"{val_s}s",
                height=30,
                corner_radius=10,
                border_width=1,
                font=("Segoe UI", 11, "bold"),
                command=lambda v=val_s: (self.timer_var.set(v), _sync_tog_presets()),
            )
            pbtn.pack(side="left", fill="x", expand=True, padx=(0, 6) if idx_p < 2 else 0)
            self._timer_preset_btns[val_s] = pbtn

        # Stepper timer (− [5] + detik) seperti Solo Studio
        stepper_row = ctk.CTkFrame(ctrl_card, fg_color="transparent")
        stepper_row.pack(fill="x", padx=12, pady=(0, 10))

        def _step_timer(delta: int):
            try:
                cur = int(self.timer_var.get().strip())
            except Exception:
                cur = 5
            nxt = max(2, min(10, cur + delta))
            self.timer_var.set(str(nxt))
            _sync_tog_presets()

        self._timer_minus_btn = ctk.CTkButton(
            stepper_row,
            text="−",
            command=lambda: _step_timer(-1),
            width=36,
            height=34,
            corner_radius=10,
            fg_color=_ST_SURF,
            hover_color=_ST_SURF_HOVER,
            border_width=1,
            border_color=_ST_BORDER,
            text_color=_ST_TXT,
            font=("Segoe UI", 14, "bold"),
        )
        self._timer_minus_btn.pack(side="left")

        vcmd = (self.register(lambda v: v == "" or (v.isdigit() and len(v) <= 2)), "%P")
        self.timer_entry = ctk.CTkEntry(
            stepper_row,
            textvariable=self.timer_var,
            width=72,
            height=34,
            corner_radius=10,
            justify="center",
            fg_color=_ST_INPUT,
            border_width=1,
            border_color=_ST_BORDER,
            text_color=_ST_TXT,
            font=("Segoe UI", 13, "bold"),
            validate="key",
            validatecommand=vcmd,
        )
        self.timer_entry.pack(side="left", fill="x", expand=True, padx=6)

        self._timer_plus_btn = ctk.CTkButton(
            stepper_row,
            text="+",
            command=lambda: _step_timer(1),
            width=36,
            height=34,
            corner_radius=10,
            fg_color=_ST_SURF,
            hover_color=_ST_SURF_HOVER,
            border_width=1,
            border_color=_ST_BORDER,
            text_color=_ST_TXT,
            font=("Segoe UI", 14, "bold"),
        )
        self._timer_plus_btn.pack(side="left")

        ctk.CTkLabel(
            stepper_row,
            text="detik",
            font=("Segoe UI", 11),
            text_color=_ST_TXT_MUTED,
        ).pack(side="left", padx=(8, 0))

        _sync_tog_presets()
        self.timer_entry.bind("<KeyRelease>", _sync_tog_presets, add="+")

        # Baris Toggle Challenge Pose (pill switch selaras Solo Studio)
        challenge_box = ctk.CTkFrame(
            ctrl_card,
            fg_color=_ST_INPUT,
            corner_radius=10,
            border_width=1,
            border_color=_ST_BORDER_SUB,
        )
        challenge_box.pack(fill="x", padx=12, pady=(0, 12))

        challenge_txt = ctk.CTkFrame(challenge_box, fg_color="transparent")
        challenge_txt.pack(side="left", fill="x", expand=True, padx=(10, 6), pady=8)
        ctk.CTkLabel(
            challenge_txt,
            text="Challenge Pose",
            font=("Segoe UI", 11, "bold"),
            text_color=_ST_TXT,
            anchor="w",
        ).pack(anchor="w")
        ctk.CTkLabel(
            challenge_txt,
            text="Tampilkan tantangan pose acak",
            font=("Segoe UI", 10),
            text_color=_ST_TXT_MUTED,
            anchor="w",
        ).pack(anchor="w")

        self.challenge_chk = ctk.CTkSwitch(
            challenge_box,
            text="",
            width=44,
            variable=self.challenge_var,
            progress_color=_ST_BLUE,
            button_color=_ST_TXT,
            button_hover_color="#FFFFFF",
        )
        self.challenge_chk.pack(side="right", padx=(0, 8), pady=8)

        # Action Stack (Selaras Solo Studio: Emerald Start + Rose Cancel + Secondary Edit)
        self.start_btn = ctk.CTkButton(
            ctrl_card,
            text=f"Mulai Foto Bersama ({self.photo_count} Take)",
            command=self.start_together_capture,
            height=44,
            corner_radius=12,
            fg_color=_ST_EMERALD,
            hover_color=_ST_EMERALD_HOVER,
            text_color=_ST_EMERALD_TXT,
            font=("Segoe UI", 13, "bold"),
        )
        self.start_btn.pack(fill="x", padx=12, pady=(0, 8))

        self.cancel_btn = ctk.CTkButton(
            ctrl_card,
            text="Batalkan Sesi",
            command=self.cancel_capture,
            height=36,
            corner_radius=10,
            fg_color=_ST_ROSE_IDLE,
            hover_color=_ST_ROSE,
            border_width=1,
            border_color=_ST_ROSE_BORDER,
            text_color=_ST_ROSE_MUTED,
            state="disabled",
            font=("Segoe UI", 12, "bold"),
        )
        self.cancel_btn.pack(fill="x", padx=12, pady=(0, 8))

        self.edit_photo_btn = ctk.CTkButton(
            ctrl_card,
            text="Edit Hasil Foto",
            command=self._handle_edit_photo_click,
            height=36,
            corner_radius=10,
            fg_color=_ST_SURF,
            hover_color=_ST_SURF_HOVER,
            border_width=1,
            border_color=_ST_BORDER_SUB,
            text_color=_ST_TXT_DIM,
            state="disabled",
            font=("Segoe UI", 12, "bold"),
        )
        self.edit_photo_btn.pack(fill="x", padx=12, pady=(0, 10))

        self.status_lbl = ctk.CTkLabel(
            ctrl_card,
            text="Bagikan link atau QR di atas agar temanmu masuk ke room ini.",
            font=("Segoe UI", 11),
            text_color=_ST_TXT_MUTED,
            wraplength=316,
            justify="left",
        )
        self.status_lbl.pack(anchor="w", padx=12, pady=(0, 12))

    def _handle_edit_photo_click(self):
        if self._destroyed:
            return
        if callable(self.on_edit_photo_click):
            self.on_edit_photo_click()

    def set_edit_photo_enabled(self, enabled: bool):
        if self._destroyed:
            return
        btn = getattr(self, "edit_photo_btn", None)
        if btn is None:
            return
        try:
            if btn.winfo_exists():
                if enabled:
                    btn.configure(
                        state="normal",
                        fg_color=_ST_BLUE,
                        hover_color=_ST_BLUE_HOVER,
                        border_color="#60A5FA",
                        text_color=_ST_TXT,
                    )
                else:
                    btn.configure(
                        state="disabled",
                        fg_color=_ST_SURF,
                        hover_color=_ST_SURF_HOVER,
                        border_color=_ST_BORDER_SUB,
                        text_color=_ST_TXT_DIM,
                    )
        except tk.TclError:
            pass

    # ── Virtual Background (Gabung 1 Tempat) ───────────────────────

    def _populate_bg_choices(self, preferred_path: str | None = None):
        all_assets = list(self._backgrounds) + list(self._custom_backgrounds)
        bg_map: dict[str, BackgroundAsset] = {}
        labels: list[str] = []
        matched_preferred: str | None = None
        norm_preferred = os.path.abspath(preferred_path) if preferred_path else None
        for asset in all_assets:
            label = asset.label
            if label in bg_map:
                idx = 2
                while f"{label} ({idx})" in bg_map:
                    idx += 1
                label = f"{label} ({idx})"
            bg_map[label] = asset
            labels.append(label)
            if norm_preferred and os.path.abspath(asset.path) == norm_preferred:
                matched_preferred = label

        self._bg_map = bg_map
        if not labels:
            self.bg_combo.configure(values=["(Belum ada gambar)"])
            self.bg_choice_var.set("(Belum ada gambar)")
            self._bg_thumb_ref = None
            self.bg_thumb_lbl.configure(image=None, text="Kosong")
            return

        self.bg_combo.configure(values=labels)
        current = self.bg_choice_var.get()
        if matched_preferred and matched_preferred in bg_map:
            chosen = matched_preferred
        elif current in bg_map:
            chosen = current
        else:
            chosen = labels[0]
        self.bg_choice_var.set(chosen)
        self._update_bg_thumb(bg_map[chosen].path)

    def _update_bg_thumb(self, image_path: str):
        if self._destroyed or not image_path or not os.path.isfile(image_path):
            return
        try:
            with Image.open(image_path) as raw:
                oriented = ImageOps.exif_transpose(raw).convert("RGB")
                thumb = ImageOps.fit(oriented, (128, 76), method=Image.LANCZOS)
            self._bg_thumb_ref = ctk.CTkImage(light_image=thumb, dark_image=thumb, size=(128, 76))
            self.bg_thumb_lbl.configure(image=self._bg_thumb_ref, text="")
        except Exception:
            logging.exception("Gagal membuat thumbnail background: %s", image_path)

    def _apply_selected_background(self):
        if self._destroyed:
            return
        enabled = bool(self.bg_removal_var.get()) and self.room.segmenter.available
        if not enabled:
            self.room.set_virtual_background(False)
            self.stage_title_lbl.configure(
                text=(
                    "1 Frame Split-2  ·  Atas: Host (Kamu)  |  Bawah: Guest (Teman)"
                    if self.room.split_vertical
                    else "1 Frame Split-2  ·  Kiri: Host (Kamu)  |  Kanan: Guest (Teman)"
                )
            )
            self.tpl_mode_lbl.configure(
                text=f"Jumlah jepretan: {self.photo_count} kali\nMode: 1 Frame Split-2"
            )
            self._last_render_key = None
            return

        label = self.bg_choice_var.get()
        asset = self._bg_map.get(label)
        bg_bgr = None
        bg_name = label if asset else "Studio"
        if asset is not None:
            bg_bgr = load_background_bgr(asset.path)
            if bg_bgr is not None:
                self._selected_bg_bgr = bg_bgr
                self._update_bg_thumb(asset.path)
            else:
                bg_bgr = self._selected_bg_bgr
                messagebox.showwarning(
                    "Gambar Background Tidak Valid",
                    f"Gagal membaca gambar:\n{asset.path}\n\nPilih background lain dari daftar.",
                )

        self.room.set_virtual_background(True, bg_bgr=bg_bgr, bg_name=bg_name)
        self.stage_title_lbl.configure(
            text=f"1 Tempat Bersama  ·  Background: {bg_name}"
        )
        self.tpl_mode_lbl.configure(
            text=f"Jumlah jepretan: {self.photo_count} kali\nMode: 1 Tempat ({bg_name})"
        )
        self._last_render_key = None

    def _on_bg_toggle(self):
        if self._destroyed:
            return
        if self.bg_removal_var.get():
            if not self.room.segmenter.available:
                self.bg_removal_var.set(False)
                messagebox.showwarning(
                    "Model AI Belum Siap",
                    "Model penghapus background belum ditemukan di folder models/.",
                )
                return
            self.bg_picker_frame.pack(fill="x", padx=12, pady=(0, 12))
            self.bg_card.configure(border_color=_ST_BLUE_HOVER)
            self._apply_selected_background()
            if hasattr(self.default_sidebar, "refresh_layout"):
                self.after_idle(self.default_sidebar.refresh_layout)
            if not self._capturing:
                self.status_lbl.configure(
                    text="Mode 1 Tempat aktif. Kedua kamera digabung dalam 1 background.",
                    text_color=_ST_EMERALD,
                )
        else:
            self.bg_picker_frame.pack_forget()
            self.bg_card.configure(border_color=_ST_BORDER_SUB)
            self._apply_selected_background()
            if hasattr(self.default_sidebar, "refresh_layout"):
                self.after_idle(self.default_sidebar.refresh_layout)
            if not self._capturing:
                self.status_lbl.configure(
                    text="Mode Split-2 standar aktif (background asli ditampilkan).",
                    text_color=_ST_TXT_MUTED,
                )

    def _on_bg_selected(self, _label: str):
        if self._destroyed:
            return
        asset = self._bg_map.get(self.bg_choice_var.get())
        if asset is not None:
            self._update_bg_thumb(asset.path)
        if self.bg_removal_var.get():
            self._apply_selected_background()

    def _pick_custom_background(self):
        if self._destroyed or self._capturing:
            return
        path = filedialog.askopenfilename(
            title="Pilih Gambar Background",
            filetypes=[
                ("File Gambar", "*.jpg *.jpeg *.png *.webp *.bmp"),
                ("Semua File", "*.*"),
            ],
        )
        if not path:
            return
        bg_bgr = load_background_bgr(path)
        if bg_bgr is None:
            messagebox.showerror(
                "Gagal Membuka Gambar",
                "File yang dipilih tidak bisa dibaca sebagai gambar background.",
            )
            return

        abs_path = os.path.abspath(path)
        existing_label = None
        for lbl, asset in self._bg_map.items():
            if os.path.abspath(asset.path) == abs_path:
                existing_label = lbl
                break

        if existing_label is not None:
            self.bg_choice_var.set(existing_label)
            self._selected_bg_bgr = bg_bgr
            self._update_bg_thumb(abs_path)
        else:
            fname = os.path.basename(abs_path)
            stem = os.path.splitext(fname)[0].replace("_", " ").replace("-", " ").strip() or "Gambar"
            custom_asset = BackgroundAsset(
                name=f"custom_{stem}",
                label=f"Kustom: {stem[:26]}",
                path=abs_path,
            )
            self._custom_backgrounds.append(custom_asset)
            self._selected_bg_bgr = bg_bgr
            self._populate_bg_choices(preferred_path=abs_path)

        if self.bg_removal_var.get():
            self._apply_selected_background()

    def _reload_backgrounds(self):
        if self._destroyed or self._capturing:
            return
        self._backgrounds = load_available_backgrounds()
        self._populate_bg_choices()
        if self.bg_removal_var.get():
            self._apply_selected_background()

    def hide_default_sidebar(self):
        if self._destroyed:
            return
        sidebar = getattr(self, "default_sidebar", None)
        if sidebar is not None:
            try:
                if sidebar.winfo_exists():
                    sidebar.pack_forget()
            except tk.TclError:
                pass

    def show_default_sidebar(self):
        if self._destroyed:
            return
        sidebar = getattr(self, "default_sidebar", None)
        if sidebar is not None:
            try:
                if sidebar.winfo_exists():
                    sidebar.pack(fill="both", expand=True)
            except tk.TclError:
                pass

    # ── Tunnel & Link Sharing ──────────────────────────────────────

    def _start_tunnel(self):
        if self._destroyed:
            return
        self.tunnel_status_lbl.configure(
            text="Menghubungkan tunnel internet (HTTPS)...",
            text_color=_ST_AMBER,
        )
        self.link_var.set("Menyiapkan link internet...")
        self.retry_tunnel_btn.configure(state="disabled")

        def _on_ready(public_base_url, provider):
            full_url = f"{public_base_url}{self.server.room_path()}"
            self._safe_ui(self._apply_share_url, full_url, f"Online via {provider} (HTTPS)", _ST_EMERALD)

        def _on_error(err_msg):
            lan_ip = get_local_ip()
            fallback_url = f"http://{lan_ip}:{self.port}{self.server.room_path()}"
            hint = (
                "Tunnel internet belum tersambung (memakai link lokal/LAN).\n"
                "Untuk akses internet stabil, pasang cloudflared."
            )
            logging.warning("[TogetherRoom] Tunnel error: %s", err_msg)
            self._safe_ui(self._apply_share_url, fallback_url, hint, _ST_AMBER)

        self.tunnel.start_async(on_ready=_on_ready, on_error=_on_error, timeout=18.0)

    def _apply_share_url(self, url: str, status_text: str, status_color: str):
        if self._destroyed:
            return
        self._active_share_url = url
        self.link_var.set(url)
        self.tunnel_status_lbl.configure(text=status_text, text_color=status_color)
        self.retry_tunnel_btn.configure(state="normal")
        self._update_qr_code(url)

    def _update_qr_code(self, url: str):
        try:
            qr = qrcode.QRCode(box_size=6, border=2)
            qr.add_data(url)
            qr.make(fit=True)
            img = qr.make_image(fill_color="#060e1f", back_color="white").convert("RGB")
            img = img.resize((120, 120), Image.LANCZOS)
            self._qr_img_ref = ctk.CTkImage(light_image=img, dark_image=img, size=(120, 120))
            self.qr_label.configure(text="", image=self._qr_img_ref)
        except Exception:
            logging.exception("Gagal membuat QR room")

    def _copy_link(self):
        url = self._active_share_url
        if not url:
            return
        try:
            self.clipboard_clear()
            self.clipboard_append(url)
            self.update()
            self.copy_btn.configure(text="Tersalin")
            self.after(1600, lambda: self._safe_ui(self.copy_btn.configure, text="Salin Link"))
        except Exception:
            pass

    def _open_in_browser(self):
        url = self.server.local_url()
        try:
            webbrowser.open(url)
        except Exception:
            pass

    # ── Host Camera Loop ───────────────────────────────────────────

    def _cam_index(self) -> int:
        selected = self.camera_var.get()
        try:
            return int(selected.split(" ")[1])
        except Exception:
            return 0

    def _start_camera(self):
        if self._destroyed:
            return
        self._cam_stop.clear()
        idx = self._cam_index()
        self._cam_thread = threading.Thread(
            target=self._camera_loop,
            args=(idx, self._cam_stop),
            daemon=True,
        )
        self._cam_thread.start()

    def _stop_camera(self):
        self._cam_stop.set()
        t = self._cam_thread
        self._cam_thread = None
        if t is not None and t.is_alive():
            t.join(timeout=1.5)

    def _restart_camera(self):
        if self._capturing:
            return
        self._stop_camera()
        self._start_camera()

    def _apply_camera_choices(self, cameras: list[str]):
        if self._destroyed or not cameras:
            return
        try:
            if self.camera_combo.winfo_exists():
                current = self.camera_var.get()
                self.camera_combo.configure(values=cameras)
                if current not in cameras:
                    self.camera_var.set(cameras[0])
        except tk.TclError:
            pass

    def _camera_loop(self, cam_index: int, stop_event: threading.Event):
        global _CACHED_CAMERAS
        cap = None
        try:
            self._host_cam_status = "Menghubungkan kamera..."
            with _CAMERA_ACCESS_LOCK:
                if stop_event.is_set():
                    return

                if _CACHED_CAMERAS is None:
                    detected = list_available_cameras()
                    _CACHED_CAMERAS = list(detected)
                    self._safe_ui(self._apply_camera_choices, list(detected))
                    if stop_event.is_set():
                        return

                cap = cv2.VideoCapture(cam_index, cv2.CAP_DSHOW)
                if not cap.isOpened():
                    cap.release()
                    cap = cv2.VideoCapture(cam_index)
                if not cap.isOpened():
                    self._host_cam_status = "Kamera Host tidak tersedia"
                    return

                cap.set(cv2.CAP_PROP_FPS, 60)
                configure_camera(
                    cap,
                    candidates=[
                        (1280, 720),
                        (640, 480),
                    ],
                )
                self._host_cam_status = "Aktif"
                try:
                    while not stop_event.is_set():
                        ok, frame = cap.read()
                        if stop_event.is_set():
                            break
                        if not ok or frame is None or frame.size == 0:
                            stop_event.wait(0.08)
                            continue
                        frame = cv2.flip(frame, 1)
                        frame = apply_filter(frame, self.current_filter)

                        # Downscale ringan di thread background agar UI Tkinter tidak terbebani 1080p
                        fh, fw = frame.shape[:2]
                        if fw > 640:
                            scale = 640 / fw
                            preview_frame = cv2.resize(
                                frame,
                                (640, max(1, int(round(fh * scale)))),
                                interpolation=cv2.INTER_LINEAR,
                            )
                        else:
                            preview_frame = frame

                        with self._cam_lock:
                            self._latest_host_frame = frame
                            self._latest_host_preview = preview_frame
                            self._host_frame_seq += 1
                        # Antrekan ke background sender (non-blocking, drop-oldest)
                        self.room.send_host_preview(preview_frame)
                        stop_event.wait(0.015)
                finally:
                    if cap is not None:
                        cap.release()
                        cap = None
        except Exception:
            self._host_cam_status = "Kamera Host error"
            logging.exception("Loop kamera Host Together gagal")
        finally:
            if cap is not None:
                try:
                    cap.release()
                except Exception:
                    pass

    def _get_latest_host_frame(self) -> np.ndarray | None:
        with self._cam_lock:
            if self._latest_host_frame is None:
                return None
            return self._latest_host_frame.copy()

    def _get_latest_host_preview(self) -> tuple[np.ndarray | None, int]:
        with self._cam_lock:
            return self._latest_host_preview, self._host_frame_seq

    def _sync_filter_pills(self):
        if self._destroyed:
            return
        for idx, btn in enumerate(getattr(self, "_quick_filter_btns", [])):
            active = idx == self.current_filter
            try:
                btn.configure(
                    fg_color=_ST_BLUE if active else _ST_BASE,
                    hover_color=_ST_BLUE_HOVER if active else _ST_SURF,
                    border_color="#60A5FA" if active else _ST_BORDER_SUB,
                    text_color=_ST_TXT if active else _ST_TXT_MUTED,
                )
            except tk.TclError:
                pass
        if hasattr(self, "filter_active_lbl"):
            try:
                self.filter_active_lbl.configure(text=get_filter_name(self.current_filter))
            except tk.TclError:
                pass

    def _select_filter(self, idx: int):
        self.current_filter = idx % FILTER_COUNT
        self._sync_filter_pills()

    def _next_filter(self):
        self._select_filter((self.current_filter + 1) % FILTER_COUNT)

    # ── Guest Connection Events ────────────────────────────────────

    def _on_guest_change_threadsafe(self, connected: bool, guest_name: str):
        self._safe_ui(self._update_guest_ui, connected, guest_name)

    def _on_transport_change_threadsafe(self, mode: str):
        self._safe_ui(self._update_transport_ui, mode)

    def _update_transport_ui(self, mode: str):
        if self._destroyed or not self.room.guest_connected:
            return
        if mode == "webrtc":
            self.guest_badge.configure(
                text=f"{self.room.guest_name}  ·  WebRTC",
                text_color=_ST_EMERALD,
            )
            if hasattr(self, "_guest_dot"):
                self._guest_dot.configure(fg_color=_ST_EMERALD)
            self._set_bottom_status(f"{self.room.guest_name} terhubung (WebRTC)", _ST_EMERALD)
            if not self._capturing:
                self.status_lbl.configure(
                    text="Video WebRTC aktif. Siap klik Mulai Foto Bersama.",
                    text_color=_ST_EMERALD,
                )
        else:
            self.guest_badge.configure(
                text=f"{self.room.guest_name}  ·  WebSocket",
                text_color=_ST_SKY,
            )
            if hasattr(self, "_guest_dot"):
                self._guest_dot.configure(fg_color=_ST_SKY)
            self._set_bottom_status(f"{self.room.guest_name} terhubung (WebSocket)", _ST_SKY)

    def _update_guest_ui(self, connected: bool, guest_name: str):
        if self._destroyed:
            return
        if connected:
            if self.room.webrtc_connected:
                self._update_transport_ui("webrtc")
            else:
                self.guest_badge.configure(
                    text=f"{guest_name} Terhubung",
                    text_color=_ST_EMERALD,
                )
                if hasattr(self, "_guest_dot"):
                    self._guest_dot.configure(fg_color=_ST_EMERALD)
                self._set_bottom_status(f"{guest_name} terhubung", _ST_EMERALD)
                self.status_lbl.configure(
                    text="Temanmu sudah masuk. Menyambungkan video WebRTC...",
                    text_color=_ST_EMERALD,
                )
        else:
            self.guest_badge.configure(
                text="Menunggu Guest...",
                text_color=_ST_AMBER,
            )
            if hasattr(self, "_guest_dot"):
                self._guest_dot.configure(fg_color=_ST_AMBER)
            self._set_bottom_status("Menunggu Guest", _ST_AMBER)
            self.status_lbl.configure(
                text="Menunggu teman membuka link room...",
                text_color=_ST_TXT_MUTED,
            )

    def _update_take_dots(self):
        if self._destroyed:
            return
        for idx, widget in enumerate(self._take_dot_widgets, start=1):
            if idx <= self._completed_takes:
                widget.configure(fg_color=_ST_EMERALD, text_color=_ST_EMERALD_TXT)
            elif idx == self._active_take:
                widget.configure(fg_color=_ST_BLUE, text_color=_ST_TXT)
            else:
                widget.configure(fg_color=_ST_SURF, text_color=_ST_TXT_MUTED)
        self.stage_hint.configure(text=f"{self._completed_takes} / {self.photo_count} Take")

    # ── Render Loop (1 Frame Split-2 on Desktop Canvas) ───────────

    def _on_sidebar_scroll(self):
        """Jeda singkat redraw stage canvas saat user aktif scroll sidebar agar UI mulus tanpa tearing."""
        self._scroll_pause_until = time.monotonic() + 0.10

    def _schedule_render(self):
        if self._destroyed:
            return
        interval_ms = 38 if self.room.bg_removal_enabled else 28
        self._render_after = self.after(interval_ms, self._render_tick)

    def _render_tick(self):
        self._render_after = None
        if self._destroyed or not self.winfo_exists():
            return
        try:
            now = time.monotonic()
            if (
                not self._capturing
                and not self._countdown_text
                and now < self._scroll_pause_until
            ):
                return
            canvas_w = self.stage_canvas.winfo_width()
            canvas_h = self.stage_canvas.winfo_height()
            if canvas_w >= 40 and canvas_h >= 40:
                is_flash = now < self._flash_until
                is_take_preview = self._take_preview_frame is not None and now < self._take_preview_until
                is_pose = self._current_pose is not None and now < self._pose_screen_until
                host_preview, host_seq = self._get_latest_host_preview()
                guest_seq = self.room.guest_frame_seq

                render_key = (
                    canvas_w,
                    canvas_h,
                    host_seq,
                    guest_seq,
                    self._countdown_text,
                    self._countdown_take_text,
                    is_flash,
                    is_take_preview,
                    is_pose,
                    self._current_pose["title"] if self._current_pose else None,
                    self.room.guest_connected,
                    self.room.bg_removal_enabled,
                    self.room.bg_version,
                )
                if render_key == self._last_render_key:
                    return
                self._last_render_key = render_key

                target_ratio = self.room.frame_size[0] / self.room.frame_size[1]
                if canvas_w / canvas_h > target_ratio:
                    draw_h = canvas_h - 8
                    draw_w = int(round(draw_h * target_ratio))
                else:
                    draw_w = canvas_w - 8
                    draw_h = int(round(draw_w / target_ratio))
                draw_w = max(80, draw_w - (draw_w % 2))
                draw_h = max(60, draw_h)

                if is_flash:
                    frame_bgr = np.full((draw_h, draw_w, 3), 255, dtype=np.uint8)
                elif is_take_preview:
                    frame_bgr = cv2.resize(
                        self._take_preview_frame, (draw_w, draw_h), interpolation=cv2.INTER_LINEAR
                    )
                else:
                    guest_frame = self.room.get_latest_guest_frame()
                    if self.room.bg_removal_enabled and draw_w > 720:
                        comp_w = 720
                        comp_h = max(60, int(round(comp_w * (draw_h / max(1, draw_w)))))
                        comp_h -= comp_h % 2
                        composed = self.room.compose_frame(
                            host_preview,
                            guest_frame,
                            target_size=(comp_w, comp_h),
                            draw_divider=False,
                            fast=True,
                            host_seq=host_seq,
                            guest_seq=guest_seq,
                            show_waiting_hint=True,
                        )
                        frame_bgr = cv2.resize(composed, (draw_w, draw_h), interpolation=cv2.INTER_LINEAR)
                    else:
                        frame_bgr = self.room.compose_frame(
                            host_preview,
                            guest_frame,
                            target_size=(draw_w, draw_h),
                            draw_divider=True,
                            fast=True,
                            host_seq=host_seq,
                            guest_seq=guest_seq,
                            show_waiting_hint=True,
                        )

                if is_pose and not is_flash:
                    frame_bgr = self._draw_pose_screen(frame_bgr, self._current_pose)

                rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
                pil_img = Image.fromarray(rgb)
                tk_img = ImageTk.PhotoImage(pil_img)
                self._canvas_img_ref = tk_img

                cx, cy = canvas_w // 2, canvas_h // 2
                left_x = cx - draw_w // 2
                top_y = cy - draw_h // 2

                self.stage_canvas.delete("all")
                self.stage_canvas.create_image(cx, cy, image=tk_img, anchor="center")
                self.stage_canvas.create_rectangle(
                    left_x, top_y, left_x + draw_w, top_y + draw_h,
                    outline=BORDER, width=2,
                )

                # Label status kamera (menyesuaikan mode Split-2 atau 1 Tempat)
                # Siku viewfinder kamera halus di 4 sudut bingkai live feed
                vf_arm = 16
                vf_col = CYAN if self.room.bg_removal_enabled else BLUE_LIGHT
                rx1 = left_x + draw_w
                by1 = top_y + draw_h
                for (vx, vy, dx, dy) in (
                    (left_x, top_y, 1, 1),
                    (rx1, top_y, -1, 1),
                    (left_x, by1, 1, -1),
                    (rx1, by1, -1, -1),
                ):
                    self.stage_canvas.create_line(vx, vy, vx + dx * vf_arm, vy, fill=vf_col, width=2)
                    self.stage_canvas.create_line(vx, vy, vx, vy + dy * vf_arm, fill=vf_col, width=2)

                if self.room.bg_removal_enabled:
                    self.stage_canvas.create_rectangle(
                        left_x + 12, top_y + 12, left_x + 148, top_y + 38,
                        fill=_ST_BASE, outline=_ST_EMERALD, width=1,
                    )
                    self.stage_canvas.create_text(
                        left_x + 80, top_y + 25,
                        text="1 TEMPAT AKTIF",
                        fill=_ST_EMERALD,
                        font=("Segoe UI", 9, "bold"),
                    )
                    if not self.room.guest_connected:
                        self.stage_canvas.create_rectangle(
                            left_x + draw_w - 148, top_y + 12, left_x + draw_w - 12, top_y + 38,
                            fill=_ST_BASE, outline=_ST_BORDER, width=1,
                        )
                        self.stage_canvas.create_text(
                            left_x + draw_w - 80, top_y + 25,
                            text="MENUNGGU GUEST",
                            fill=_ST_AMBER,
                            font=("Segoe UI", 9, "bold"),
                        )
                else:
                    self.stage_canvas.create_rectangle(
                        left_x + 12, top_y + 12, left_x + 132, top_y + 38,
                        fill=_ST_BASE, outline=_ST_BORDER, width=1,
                    )
                    self.stage_canvas.create_text(
                        left_x + 72, top_y + 25,
                        text="HOST (KAMU)",
                        fill=_ST_TXT,
                        font=("Segoe UI", 9, "bold"),
                    )

                    guest_tag_color = _ST_EMERALD if self.room.guest_connected else _ST_AMBER
                    if self.room.split_vertical:
                        gx0, gy0 = left_x + 12, top_y + draw_h // 2 + 12
                    else:
                        gx0, gy0 = left_x + draw_w - 142, top_y + 12
                    self.stage_canvas.create_rectangle(
                        gx0, gy0, gx0 + 130, gy0 + 26,
                        fill=_ST_BASE, outline=_ST_BORDER, width=1,
                    )
                    self.stage_canvas.create_text(
                        gx0 + 65, gy0 + 13,
                        text="GUEST (TEMAN)",
                        fill=guest_tag_color,
                        font=("Segoe UI", 9, "bold"),
                    )

                # Overlay countdown sinkron
                if self._countdown_text:
                    self.stage_canvas.create_oval(
                        cx - 72, cy - 72, cx + 72, cy + 72,
                        fill=BG_DARK, outline=CYAN, width=4,
                    )
                    self.stage_canvas.create_text(
                        cx, cy,
                        text=self._countdown_text,
                        fill="#ffffff",
                        font=("Segoe UI", 56, "bold"),
                    )
                    if self._countdown_take_text:
                        self.stage_canvas.create_rectangle(
                            cx - 78, top_y + 14, cx + 78, top_y + 42,
                            fill=BG_DARK, outline=CYAN, width=1,
                        )
                        self.stage_canvas.create_text(
                            cx, top_y + 28,
                            text=self._countdown_take_text,
                            fill=CYAN,
                            font=("Segoe UI", 11, "bold"),
                        )

                # Label pose aktif selama countdown
                if self._countdown_text and self._current_pose:
                    self.stage_canvas.create_rectangle(
                        cx - 120, top_y + draw_h - 46, cx + 120, top_y + draw_h - 14,
                        fill=BG_DARK, outline=ORANGE, width=1,
                    )
                    self.stage_canvas.create_text(
                        cx, top_y + draw_h - 30,
                        text=f"POSE: {self._current_pose['title']}",
                        fill=ORANGE,
                        font=("Segoe UI", 12, "bold"),
                    )
        except Exception:
            logging.exception("Gagal merender split canvas")
        finally:
            self._schedule_render()

    # ── Synchronized Multi-Take Capture ────────────────────────────

    def _motion_size(self) -> tuple[int, int]:
        """Ukuran frame GIF = rasio frame template (bukan 640x400 tetap) supaya tidak terpotong."""
        fw, fh = self.room.frame_size
        scale = min(1.0, MOTION_MAX_WIDTH / fw, MOTION_MAX_HEIGHT / fh)
        w = max(2, int(round(fw * scale)) // 2 * 2)
        h = max(2, int(round(fh * scale)) // 2 * 2)
        return w, h

    def _pick_pose(self) -> dict | None:
        if not self.challenge_var.get():
            return None
        pool = [p for p in POSE_CHALLENGES if p["title"] not in self._used_poses] or POSE_CHALLENGES
        pose = random.choice(pool)
        self._used_poses.append(pose["title"])
        return pose

    def _get_pose_image(self, pose: dict):
        title = pose["title"]
        if title not in self._pose_img_cache:
            base_dir = os.path.dirname(os.path.abspath(camera_engine.__file__))
            self._pose_img_cache[title] = cv2.imread(
                os.path.join(base_dir, pose["image"]), cv2.IMREAD_UNCHANGED
            )
        return self._pose_img_cache[title]

    def _draw_pose_screen(self, frame_bgr: np.ndarray, pose: dict) -> np.ndarray:
        """Layar 'CHALLENGE POSE' di canvas Host (gaya sama dengan mode solo)."""
        h, w = frame_bgr.shape[:2]
        out = cv2.addWeighted(np.zeros_like(frame_bgr), 0.55, frame_bgr, 0.45, 0)
        scale = max(0.5, min(w, h) / 600)

        size = max(60, int(min(w, h) * 0.38))
        top = int(h * 0.18)
        img = self._get_pose_image(pose)
        if img is not None:
            icon = cv2.resize(img, (size, size), interpolation=cv2.INTER_AREA)
            out = overlay_png(out, icon, (w - size) // 2, top)

        def centered(text, y, sc, color, thick, font=cv2.FONT_HERSHEY_DUPLEX):
            (tw, _), _ = cv2.getTextSize(text, font, sc, thick)
            cv2.putText(out, text, (max(4, (w - tw) // 2), y), font, sc, color, thick, cv2.LINE_AA)

        centered("CHALLENGE POSE", int(h * 0.11), 0.9 * scale, (0, 255, 255), 2)
        base = top + size + int(44 * scale)
        centered(pose["title"], base, 1.1 * scale, (255, 255, 255), 2)
        centered(pose["desc"], base + int(40 * scale), 0.6 * scale, (220, 220, 220), 1, cv2.FONT_HERSHEY_SIMPLEX)
        centered("Get Ready!", base + int(86 * scale), 0.8 * scale, (0, 255, 200), 2)
        return out

    def _run_pose_screen(self, take_num: int) -> bool:
        """Tampilkan challenge 2 detik di Host & Guest. False jika dibatalkan."""
        pose = self._pick_pose()
        self._current_pose = pose
        if pose is None:
            return True
        hold = 2.0
        self._pose_screen_until = time.monotonic() + hold
        self.room.notify_pose(pose, take_num, self.photo_count, int(hold * 1000))
        end = self._pose_screen_until
        while time.monotonic() < end:
            if self._capture_cancel.is_set() or self._destroyed:
                self._pose_screen_until = 0.0
                return False
            time.sleep(0.05)
        self._pose_screen_until = 0.0
        return True

    def _selected_timer_seconds(self) -> int:
        try:
            val = int(self.timer_var.get().strip())
        except (TypeError, ValueError):
            val = 5
        val = max(2, min(10, val))
        self.timer_var.set(str(val))
        return val

    def start_together_capture(self, _event=None):
        if self._destroyed or self._capturing:
            return
        if not self.room.guest_connected:
            proceed = messagebox.askyesno(
                "Teman Belum Bergabung",
                "Guest belum terhubung ke room ini.\n\n"
                "Apakah kamu tetap ingin mencoba foto sekarang (sisi kanan akan kosong), "
                "atau klik No untuk menunggu teman masuk lewat link?",
            )
            if not proceed:
                return

        if self._get_latest_host_frame() is None:
            messagebox.showerror(
                "Kamera Host Belum Siap",
                "Kamera Host belum mengirim gambar. Periksa pilihan kamera terlebih dahulu.",
            )
            return

        timer_sec = self._selected_timer_seconds()
        self.room.timer_seconds = timer_sec
        self._capturing = True
        self._capture_cancel.clear()
        self._completed_takes = 0
        self._active_take = 1
        self._used_poses = []
        self._set_capture_controls(True)
        self._update_take_dots()

        threading.Thread(
            target=self._capture_worker,
            args=(timer_sec,),
            daemon=True,
        ).start()

    def cancel_capture(self):
        if not self._capturing:
            return
        self._capture_cancel.set()
        self.status_lbl.configure(text="Membatalkan sesi foto...", text_color=_ST_AMBER)
        self._set_bottom_status("Membatalkan...", _ST_AMBER)

    def _set_capture_controls(self, capturing: bool):
        if self._destroyed:
            return
        self.start_btn.configure(state="disabled" if capturing else "normal")
        self.cancel_btn.configure(
            state="normal" if capturing else "disabled",
            fg_color=_ST_ROSE if capturing else _ST_ROSE_IDLE,
            hover_color=_ST_ROSE_HOVER if capturing else _ST_ROSE,
            border_color=_ST_ROSE if capturing else _ST_ROSE_BORDER,
            text_color=_ST_TXT if capturing else _ST_ROSE_MUTED,
        )
        self.back_btn.configure(state="disabled" if capturing else "normal")
        self.camera_combo.configure(state="disabled" if capturing else "readonly")
        self.timer_entry.configure(state="disabled" if capturing else "normal")
        for btn_attr in ("_timer_minus_btn", "_timer_plus_btn"):
            b = getattr(self, btn_attr, None)
            if b is not None:
                b.configure(state="disabled" if capturing else "normal")
        if hasattr(self, "bg_switch"):
            bg_switch_state = "disabled" if (capturing or not self.room.segmenter.available) else "normal"
            self.bg_switch.configure(state=bg_switch_state)
        if hasattr(self, "bg_combo"):
            self.bg_combo.configure(state="disabled" if capturing else "readonly")
        if hasattr(self, "bg_browse_btn"):
            self.bg_browse_btn.configure(state="disabled" if capturing else "normal")
        if hasattr(self, "bg_refresh_btn"):
            self.bg_refresh_btn.configure(state="disabled" if capturing else "normal")
        if hasattr(self, "challenge_chk"):
            self.challenge_chk.configure(state="disabled" if capturing else "normal")
        if capturing:
            self._set_bottom_status("Mengambil foto...", _ST_AMBER)
        else:
            if self.room.guest_connected:
                self._set_bottom_status(f"{self.room.guest_name} terhubung", _ST_EMERALD)
            else:
                self._set_bottom_status("Siap", _ST_EMERALD)

    def _capture_worker(self, timer_sec: int):
        captured_photos = []
        motion_clips = []
        target_size = self.room.frame_size

        try:
            for take_idx in range(1, self.photo_count + 1):
                if self._capture_cancel.is_set() or self._destroyed:
                    break

                self._active_take = take_idx
                self._safe_ui(self._update_take_dots)
                self._safe_ui(
                    self.status_lbl.configure,
                    text=f"Bersiap untuk Take {take_idx} dari {self.photo_count}...",
                    text_color=_ST_AMBER,
                )

                if not self._run_pose_screen(take_idx):
                    break

                pre_roll = []
                # Hitung mundur sinkron ke Host & Guest
                for sec in range(timer_sec, 0, -1):
                    if self._capture_cancel.is_set() or self._destroyed:
                        break
                    self._countdown_take_text = f"TAKE {take_idx} / {self.photo_count}"
                    self._countdown_text = str(sec)
                    self.room.notify_countdown(
                        take_idx, self.photo_count, sec,
                        pose_title=(self._current_pose or {}).get("title"),
                    )
                    threading.Thread(target=lambda: _beep(760, 75), daemon=True).start()

                    # Kumpulkan frame gerakan untuk GIF selama detik countdown berjalan
                    step_end = time.monotonic() + 1.0
                    while time.monotonic() < step_end:
                        if self._capture_cancel.is_set() or self._destroyed:
                            break
                        if len(pre_roll) < PRE_ROLL_FRAMES:
                            h_frame = self._get_latest_host_frame()
                            g_frame = self.room.get_latest_guest_frame()
                            if h_frame is not None:
                                mini = self.room.compose_frame(
                                    h_frame,
                                    g_frame,
                                    target_size=self._motion_size(),
                                    draw_divider=False,
                                    fast=True,
                                    show_waiting_hint=False,
                                )
                                pre_roll.append(_shrink_motion_frame(mini))
                        time.sleep(0.14)

                if self._capture_cancel.is_set() or self._destroyed:
                    break

                # Momen JEPRET serentak!
                self._countdown_text = None
                self._countdown_take_text = None
                self._current_pose = None
                self.room.prepare_take_capture(take_idx)
                self.room.notify_capture_now(take_idx, self.photo_count)

                host_hd = self._get_latest_host_frame()
                self._flash_until = time.monotonic() + 0.14
                threading.Thread(target=lambda: _beep(1250, 95), daemon=True).start()

                guest_hd = self.room.wait_guest_capture(take_idx, timeout=4.0)
                merged_bgr = self.room.compose_frame(
                    host_hd,
                    guest_hd,
                    target_size=target_size,
                    draw_divider=False,
                    fast=False,
                    show_waiting_hint=False,
                )
                captured_photos.append(merged_bgr)
                motion_clips.append(pre_roll + [_shrink_motion_frame(merged_bgr)])

                self._completed_takes = take_idx
                self._active_take = 0
                self._take_preview_frame = merged_bgr
                self._take_preview_until = time.monotonic() + 1.1
                self.room.notify_take_saved(take_idx, self.photo_count, merged_bgr)
                self._safe_ui(self._update_take_dots)

                if take_idx < self.photo_count:
                    # Jeda singkat antar take supaya peserta bisa ganti pose
                    pause_end = time.monotonic() + 1.25
                    while time.monotonic() < pause_end:
                        if self._capture_cancel.is_set() or self._destroyed:
                            break
                        time.sleep(0.05)

            self._countdown_text = None
            self._countdown_take_text = None
            self._current_pose = None

            if self._capture_cancel.is_set() or self._destroyed or len(captured_photos) != self.photo_count:
                self.room.reset_for_retake()
                self._safe_ui(self._finish_cancelled_ui)
                return

            self.room.notify_processing("Host sedang memilih AI Upscale & menyusun template...")
            self._safe_ui(self._finish_capture_success_ui, captured_photos, motion_clips, timer_sec)
        except Exception as exc:
            logging.exception("Sesi foto Play Together gagal")
            self._countdown_text = None
            self._countdown_take_text = None
            self._safe_ui(self._finish_error_ui, exc)

    def _finish_cancelled_ui(self):
        if self._destroyed:
            return
        self._capturing = False
        self._completed_takes = 0
        self._active_take = 0
        self._set_capture_controls(False)
        self._update_take_dots()
        self.status_lbl.configure(text="Sesi dibatalkan. Siap dicoba lagi.", text_color=FG_MUTED)

    def _finish_error_ui(self, exc: Exception):
        if self._destroyed:
            return
        self._capturing = False
        self._set_capture_controls(False)
        self.status_lbl.configure(text="Sesi foto gagal.", text_color=_ST_ROSE)
        messagebox.showerror("Sesi Foto Gagal", f"Terjadi kesalahan saat foto bersama:\n{exc}")

    def _finish_capture_success_ui(self, captured_photos, motion_clips, timer_sec: int):
        if self._destroyed:
            return
        self._capturing = False
        self._set_capture_controls(False)
        self.status_lbl.configure(
            text="Semua take selesai. Memilih skala AI Upscale...",
            text_color=_ST_EMERALD,
        )
        if self.on_session_complete:
            self.on_session_complete(
                captured_photos=captured_photos,
                motion_clips=motion_clips,
                timer_seconds=timer_sec,
                filter_idx=self.current_filter,
                camera_index=self._cam_index(),
                together_page=self,
            )

    def reset_room_for_retake(self):
        """Dipanggil saat Host klik Ulang Semua dari PreviewWindow."""
        if self._destroyed:
            return
        self._completed_takes = 0
        self._active_take = 0
        self._take_preview_frame = None
        self.room.reset_for_retake()
        self._update_take_dots()
        self._set_capture_controls(False)
        self.status_lbl.configure(
            text="Siap mengulang sesi foto bersama di room yang sama!",
            text_color=GREEN,
        )

    def retake_single_take(self, photo_index: int, on_done):
        """Ambil ulang 1 take tertentu secara sinkron bersama Guest di room yang sama."""
        if self._destroyed or self._capturing:
            if on_done:
                on_done(None, None)
            return

        timer_sec = self._selected_timer_seconds()
        take_num = photo_index + 1
        self._capturing = True
        self._capture_cancel.clear()
        self._active_take = take_num
        self._set_capture_controls(True)
        self._update_take_dots()
        self.status_lbl.configure(
            text=f"Mengulang Foto {take_num} dari {self.photo_count} bersama Guest...",
            text_color=_ST_AMBER,
        )

        def _worker():
            merged_bgr = None
            motion_clip = None
            try:
                if not self._run_pose_screen(take_num):
                    return

                pre_roll = []
                for sec in range(timer_sec, 0, -1):
                    if self._capture_cancel.is_set() or self._destroyed:
                        break
                    self._countdown_take_text = f"ULANG FOTO {take_num} / {self.photo_count}"
                    self._countdown_text = str(sec)
                    self.room.notify_countdown(
                        take_num, self.photo_count, sec,
                        pose_title=(self._current_pose or {}).get("title"),
                    )
                    threading.Thread(target=lambda: _beep(760, 75), daemon=True).start()

                    step_end = time.monotonic() + 1.0
                    while time.monotonic() < step_end:
                        if self._capture_cancel.is_set() or self._destroyed:
                            break
                        if len(pre_roll) < PRE_ROLL_FRAMES:
                            h_frame = self._get_latest_host_frame()
                            g_frame = self.room.get_latest_guest_frame()
                            if h_frame is not None:
                                mini = self.room.compose_frame(
                                    h_frame,
                                    g_frame,
                                    target_size=self._motion_size(),
                                    draw_divider=False,
                                    fast=True,
                                    show_waiting_hint=False,
                                )
                                pre_roll.append(_shrink_motion_frame(mini))
                        time.sleep(0.14)

                self._countdown_text = None
                self._countdown_take_text = None

                if not self._capture_cancel.is_set() and not self._destroyed:
                    self._current_pose = None
                    self.room.prepare_take_capture(take_num)
                    self.room.notify_capture_now(take_num, self.photo_count)
                    host_hd = self._get_latest_host_frame()
                    self._flash_until = time.monotonic() + 0.14
                    threading.Thread(target=lambda: _beep(1250, 95), daemon=True).start()

                    guest_hd = self.room.wait_guest_capture(take_num, timeout=4.0)
                    merged_bgr = self.room.compose_frame(
                        host_hd,
                        guest_hd,
                        target_size=self.room.frame_size,
                        draw_divider=False,
                        fast=False,
                        show_waiting_hint=False,
                    )
                    motion_clip = pre_roll + [_shrink_motion_frame(merged_bgr)]
                    self._take_preview_frame = merged_bgr
                    self._take_preview_until = time.monotonic() + 1.0
                    self.room.notify_take_saved(take_num, self.photo_count, merged_bgr)
                    self.room.notify_processing(f"Memperbarui Foto {take_num} ke template...")
            except Exception:
                logging.exception("Retake 1 foto Play Together gagal")
                merged_bgr = None
                motion_clip = None
            finally:
                self._countdown_text = None
                self._countdown_take_text = None
                self._current_pose = None
                self._safe_ui(self._finish_single_retake_ui, merged_bgr, motion_clip, on_done)

        threading.Thread(target=_worker, daemon=True).start()

    def _finish_single_retake_ui(self, merged_bgr, motion_clip, on_done):
        if not self._destroyed:
            self._capturing = False
            self._active_take = 0
            self._set_capture_controls(False)
            self._update_take_dots()
        if on_done:
            on_done(merged_bgr, motion_clip)

    # ── Lifecycle & Cleanup ────────────────────────────────────────

    def _safe_ui(self, fn, *args, **kwargs):
        if self._destroyed:
            return
        try:
            if self.winfo_exists():
                self.after(0, lambda: fn(*args, **kwargs))
        except (tk.TclError, RuntimeError):
            pass

    def _on_widget_destroy(self, event=None):
        if event is not None and event.widget is not self:
            return
        self.cleanup(blocking=False)

    def _handle_back(self):
        self._capture_cancel.set()
        self._capturing = False
        on_back = self.on_back
        self.on_back = None
        self.cleanup(blocking=False)
        if on_back:
            on_back()

    def cleanup(self, blocking: bool = False):
        if self._destroyed:
            if blocking:
                t = getattr(self, "_teardown_thread", None)
                if t is not None and t.is_alive():
                    t.join(timeout=2.5)
            return
        self._destroyed = True
        self._capturing = False
        self._capture_cancel.set()
        self._cam_stop.set()
        if self._render_after is not None:
            try:
                self.after_cancel(self._render_after)
            except tk.TclError:
                pass
            self._render_after = None

        # Putuskan semua callback UI terlebih dahulu agar tidak ada update ke widget yang ditutup
        self.on_session_complete = None
        self.on_edit_photo_click = None
        self.room.on_guest_change = None
        self.room.on_transport_change = None
        self.room.on_guest_upload_request = None
        had_guest = bool(self.room.guest_connected)

        # Tandai room sudah ditutup agar request HTTP/WS baru langsung ditolak
        self.room._closed_event.set()
        self.room._host_send_event.set()

        server = self.server
        tunnel = self.tunnel
        cam_thread = self._cam_thread
        self._cam_thread = None
        room_id = self.room.room_id

        def _teardown():
            # 1. Tutup server & room DULU saat tunnel masih hidup agar pesan room_closed sampai ke Guest
            try:
                server.stop()
            except Exception:
                logging.exception("Gagal menghentikan server room %s", room_id)

            if had_guest:
                time.sleep(0.15)

            # 2. Hentikan tunnel (cloudflared / ngrok / ssh)
            try:
                tunnel.stop()
            except Exception:
                logging.exception("Gagal menghentikan tunnel room %s", room_id)

            # 3. Pastikan thread kamera selesai melepas DirectShow
            if cam_thread is not None and cam_thread.is_alive():
                cam_thread.join(timeout=2.0)

            logging.info("[TogetherRoom] Room %s berhasil ditutup.", room_id)

        teardown_thread = threading.Thread(
            target=_teardown,
            daemon=True,
            name=f"TogetherCleanup-{room_id}",
        )
        self._teardown_thread = teardown_thread
        teardown_thread.start()
        if blocking:
            teardown_thread.join(timeout=2.5)
