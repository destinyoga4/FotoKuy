import ctypes
import customtkinter as ctk
import sys
import tkinter as tk
from tkinter import messagebox
import os
import json
import threading
import queue
import logging
from logging.handlers import RotatingFileHandler
import cv2
import numpy as np
from PIL import Image, ImageTk
from datetime import datetime
from naming import build_paths, new_sid
from camera_engine import PhotoBoothEngine, list_available_cameras, get_group_guide_box
from preview_window import PreviewWindow
from print_manager import PrintDialog
from upscale_window import UpscaleWindow
from upscale_engine import AIUpscaler
from filter_engine import apply_filter, get_filter_name, FILTER_COUNT, FILTER_NAMES
from idle_timer import IdleTimer
from ui.home import HomePage
from ui.templateMenu import TemplatePage
from ui.templatePreview import TemplatePreviewPage
from ui.togetherRoom import TogetherRoomPage
from ui.templateSetup import TemplateSetupPage
from ui.templatePaint import TemplatePaintPage
from ui.templateUpload import TemplateUploadPage
from ui.templateSlotEditor import TemplateSlotEditorPage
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
    BORDER_GLOW,
    CYAN,
    EMERALD_TEXT,
    FG_DARK,
    FG_MUTED,
    FG_SOFT,
    FG_TEXT,
    GREEN,
    GREEN_HOVER,
    INDIGO,
    INDIGO_HOVER,
    ORANGE,
    PINK_DISABLED_BG,
    PINK_DISABLED_TEXT,
    ROYAL_BLUE_BRIGHT,
    YELLOW,
    bind_smooth_scroll,
<<<<<<< HEAD
    get_heading_font,
    get_ui_font,
=======
    draw_step_pills,
>>>>>>> 2ea9b28ebfcba275ca05cc99dd84fc8ae4f8ea00
    render_brand_camera_icon,
    render_wave_strip,
)


# ── Theme ──────────────────────────────────────────────────────────
ctk.set_appearance_mode("Dark")
ctk.set_default_color_theme("blue")

# Shared geometry keeps visual rhythm consistent across the main window.
CONTENT_GAP = 12
CARD_WIDTH = 214
THUMB_SIZE = (190, 148)
CONTROL_HEIGHT = 36
CORNER_RADIUS = 14


# ══════════════════════════════════════════════════════════════════
# Template Card
# ══════════════════════════════════════════════════════════════════

class TemplateCard(ctk.CTkFrame):
    def __init__(self, master, template_data, on_click, **kwargs):
        super().__init__(
            master,
            fg_color=BG_CARD,
            corner_radius=CORNER_RADIUS,
            border_width=1,
            border_color=BORDER,
            width=CARD_WIDTH,
            **kwargs,
        )
        self.template_data = template_data
        self.on_click = on_click
        self._hovered = False
        self._selected = False

        # Thumbnail
        thumb_path = os.path.join(
            os.path.dirname(template_data.get("overlay_full_path", "")), "thumbnail.png"
        )
        if os.path.exists(thumb_path):
            pil_img = Image.open(thumb_path)
            self.thumb_img = ctk.CTkImage(light_image=pil_img, dark_image=pil_img, size=THUMB_SIZE)
        else:
            placeholder = Image.new("RGB", (THUMB_SIZE[0], THUMB_SIZE[1]), (35, 52, 79))
            self.thumb_img = ctk.CTkImage(light_image=placeholder, dark_image=placeholder, size=THUMB_SIZE)

        self.btn = ctk.CTkButton(
            self,
            text="",
            image=self.thumb_img,
            command=lambda: on_click(template_data),
            fg_color="transparent",
            hover_color="#2a2a5a",
            width=198,
            height=156,
            corner_radius=10,
            border_width=0,
        )
        self.btn.pack(padx=8, pady=(10, 2))

        self.lbl = ctk.CTkLabel(
            self,
            text=template_data.get("name", "Template"),
            font=("Segoe UI", 13, "bold"),
            text_color=FG_TEXT,
        )
        self.lbl.pack(pady=(2, 12))

        # Hover glow via configure border color
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.btn.bind("<Enter>", self._on_enter)
        self.btn.bind("<Leave>", self._on_leave)

    def set_selected(self, selected):
        self._selected = bool(selected)
        self._sync_border()

    def _sync_border(self):
        if self._hovered or self._selected:
            self.configure(border_color=ACCENT, border_width=2)
        else:
            self.configure(border_color=BORDER, border_width=1)

    def _on_enter(self, _event=None):
        self._hovered = True
        self._sync_border()

    def _on_leave(self, _event=None):
        self._hovered = False
        self._sync_border()


# ══════════════════════════════════════════════════════════════════
# Live Camera Sidebar
# ══════════════════════════════════════════════════════════════════

_CAMERA_OPEN_LOCK = threading.Lock()


class LiveCamSidebar(ctk.CTkFrame):
    """Mini live camera preview di sidebar."""

    PREVIEW_W = 240
    PREVIEW_H = 180

    def __init__(
        self,
        master,
        preview_width=640,
        preview_height=480,
        show_filter_button=True,
        fill_parent=False,
        **kwargs
    ):
        super().__init__(
            master,
            fg_color=BG_MID if fill_parent else BG_CARD,
            corner_radius=16 if fill_parent else CORNER_RADIUS,
            border_width=1,
            border_color=BORDER,
            **kwargs
        )

        # Ukuran preview dinamis.
        self.preview_width = preview_width
        self.preview_height = preview_height
        self.show_filter_button = show_filter_button
        self.fill_parent = fill_parent

        # State kamera dan thread.
        self._stop_event = threading.Event()
        self._thread = None
        self._frame_queue = queue.Queue(maxsize=1)
        self._camera_status = "Menunggu kamera..."
        self._displayed_status = None
        self._start_after = None
        self._poll_after = None
        self._destroyed = False
        self._canvas_img_id = None
        self.current_filter = 0

        # Status kamera.
        if not self.fill_parent:
            self._status_label = ctk.CTkLabel(
                self,
                text="Menunggu kamera...",
                font=("Segoe UI", 13, "bold"),
                text_color=ORANGE,
            )
            self._status_label.pack(pady=(12, 4))

        # Canvas untuk menampilkan frame OpenCV.
        self.canvas = tk.Canvas(
            self,
            bg="#050b16",
            highlightthickness=0,
            bd=0,
            relief="flat"
        )

        if self.fill_parent:
            self.canvas.pack(
                fill="both",
                expand=True,
                padx=8,
                pady=(8, 6),
            )
            # Studio control strip ramping di bawah viewfinder (status kamera + ganti filter 1 klik)
            studio_bar = ctk.CTkFrame(
                self,
                fg_color=BG_DARK,
                corner_radius=10,
                border_width=1,
                border_color=BORDER,
                height=38,
            )
            studio_bar.pack(fill="x", padx=8, pady=(0, 8))
            studio_bar.pack_propagate(False)

            self._status_label = ctk.CTkLabel(
                studio_bar,
                text="●  Menunggu kamera...",
                font=("Segoe UI", 11, "bold"),
                text_color=ORANGE,
                anchor="w",
            )
            self._status_label.pack(side="left", padx=(12, 8))

            self._filter_label = ctk.CTkButton(
                studio_bar,
                text=f"Filter: {get_filter_name(self.current_filter)}  ↻",
                command=self._next_filter,
                fg_color=BG_SURFACE,
                hover_color=BG_SURFACE_HOVER,
                border_width=1,
                border_color=BORDER,
                text_color=CYAN,
                font=("Segoe UI", 11, "bold"),
                height=26,
                width=146,
                corner_radius=13,
            )
            self._filter_label.pack(side="right", padx=(6, 8), pady=5)
        else:
            self.canvas.configure(
                width=self.preview_width,
                height=self.preview_height
            )

            self.canvas.pack(
                padx=12,
                pady=4
            )

            # Nama filter aktif.
            self._filter_label = ctk.CTkLabel(
                self,
                text=(
                    "Filter aktif  •  "
                    f"{get_filter_name(self.current_filter)}"
                ),
                font=("Segoe UI", 11, "bold"),
                text_color=CYAN,
                anchor="w"
            )
            self._filter_label.pack(
                pady=(2, 8)
            )

        self.canvas.bind(
            "<Configure>",
            self._on_canvas_resize
        )

<<<<<<< HEAD
        # Bar indikator & quick-select filter tepat di bawah layar kamera
        self._filter_pills: list[ctk.CTkButton] = []
        filter_bar = ctk.CTkFrame(self, fg_color="transparent")
        filter_bar.pack(fill="x", padx=12, pady=(2, 8))

        self._filter_label = ctk.CTkLabel(
            filter_bar,
            text=(
                "Filter aktif  •  "
                f"{get_filter_name(self.current_filter)}"
            ),
            font=(get_ui_font(), 11, "bold"),
            text_color=CYAN,
            anchor="w",
        )
        self._filter_label.pack(side="left", padx=(2, 10))

        if self.fill_parent:
            pills_wrap = ctk.CTkFrame(filter_bar, fg_color="transparent")
            pills_wrap.pack(side="right")
            ui_font = get_ui_font()
            for idx, fname in enumerate(FILTER_NAMES):
                pill = ctk.CTkButton(
                    pills_wrap,
                    text=fname.title(),
                    height=26,
                    width=max(58, len(fname) * 7 + 16),
                    corner_radius=13,
                    font=(ui_font, 10, "bold"),
                    border_width=1,
                    command=lambda i=idx: self.set_filter(i),
                )
                pill.pack(side="left", padx=(4, 0))
                self._filter_pills.append(pill)
            self._sync_filter_pills()

=======
>>>>>>> 2ea9b28ebfcba275ca05cc99dd84fc8ae4f8ea00
        if self.show_filter_button:
            self.filter_button = ctk.CTkButton(
                self,
                text="🔄 Ganti Filter",
                command=self._next_filter,
                fg_color=BG_SURFACE,
                hover_color=BG_SURFACE_HOVER,
                border_width=1,
                border_color=BORDER_GLOW,
                font=(get_ui_font(), 11, "bold"),
                width=176,
                height=CONTROL_HEIGHT,
                corner_radius=18
            )
            self.filter_button.pack(
                pady=(4, 12)
            )

        # Mulai polling frame dari antrean kamera ke canvas.
        self._poll_after = self.after(
            35,
            self._poll_frame
        )
        

    def start(self, cam_index=0):
        if self._destroyed:
            return
        if not self.stop(timeout=0):
            self._camera_status = "Menunggu kamera..."
            self._start_after = self.after(500, self.start, cam_index)
            return
        self._camera_status = "Menghubungkan kamera..."
        self._stop_event = threading.Event()
        self._thread = threading.Thread(
            target=self._loop, args=(cam_index, self._stop_event), daemon=True
        )
        self._thread.start()

    def stop(self, timeout=1.0):
        if self._start_after is not None:
            self.after_cancel(self._start_after)
            self._start_after = None
        self._stop_event.set()
        thread = self._thread
        if thread and thread.is_alive() and thread is not threading.current_thread():
            thread.join(timeout=timeout)
        # Capture hanya dilepas oleh thread pemiliknya, setelah read() selesai.
        if thread and thread.is_alive():
            return False
        self._thread = None
        try:
            self._frame_queue.get_nowait()
        except queue.Empty:
            pass
        return True

    def destroy(self):
        self._destroyed = True
        self.stop()
        if self._poll_after is not None:
            self.after_cancel(self._poll_after)
        super().destroy()

<<<<<<< HEAD
    def set_filter(self, filter_idx: int):
        self.current_filter = int(filter_idx) % FILTER_COUNT
        self._filter_label.configure(text=f"Filter aktif  •  {get_filter_name(self.current_filter)}")
        self._sync_filter_pills()

    def _sync_filter_pills(self):
        for idx, pill in enumerate(getattr(self, "_filter_pills", [])):
            active = idx == self.current_filter
            try:
                if pill.winfo_exists():
                    if active:
                        pill.configure(
                            fg_color=ROYAL_BLUE_BRIGHT,
                            hover_color=BLUE_HOVER,
                            border_color=CYAN,
                            text_color=FG_TEXT,
                        )
                    else:
                        pill.configure(
                            fg_color=BG_CARD,
                            hover_color=BG_SURFACE,
                            border_color=BORDER,
                            text_color=FG_SOFT,
                        )
            except tk.TclError:
                pass

    def _next_filter(self):
        self.set_filter(self.current_filter + 1)
=======
    def _next_filter(self):
        self.current_filter = (self.current_filter + 1) % FILTER_COUNT
        name = get_filter_name(self.current_filter)
        if self.fill_parent:
            self._filter_label.configure(text=f"Filter: {name}  ↻")
        else:
            self._filter_label.configure(text=f"Filter aktif  •  {name}")
>>>>>>> 2ea9b28ebfcba275ca05cc99dd84fc8ae4f8ea00

    def _on_canvas_resize(self, event):
        if event.width <= 1 or event.height <= 1:
            return

        self.preview_width = event.width
        self.preview_height = event.height

    def _resize_frame_bgr(self, frame_bgr):
        """Crop & resize cepat memakai cv2 (C++/SIMD) tanpa menyentuh widget Tk dari worker thread."""
        target_w = max(int(self.preview_width), 2)
        target_h = max(int(self.preview_height), 2)
        img_h, img_w = frame_bgr.shape[:2]
        if img_w <= 0 or img_h <= 0:
            return frame_bgr

        if self.fill_parent:
            image_ratio = img_w / img_h
            canvas_ratio = target_w / target_h
            if image_ratio > canvas_ratio:
                new_w = max(1, int(img_h * canvas_ratio))
                left = max(0, (img_w - new_w) // 2)
                frame_bgr = frame_bgr[:, left : left + new_w]
            else:
                new_h = max(1, int(img_w / canvas_ratio))
                top = max(0, (img_h - new_h) // 2)
                frame_bgr = frame_bgr[top : top + new_h, :]
            return cv2.resize(frame_bgr, (target_w, target_h), interpolation=cv2.INTER_LINEAR)

        scale = min(target_w / img_w, target_h / img_h, 1.0)
        nw = max(1, int(img_w * scale))
        nh = max(1, int(img_h * scale))
        return cv2.resize(frame_bgr, (nw, nh), interpolation=cv2.INTER_LINEAR)

    def _loop(self, cam_index, stop_event):
        cap = None

        try:
            self._camera_status = "Menghubungkan kamera..."

            print(
                f"[CAMERA] Membuka kamera index {cam_index}"
            )

            # Backend utama untuk Windows (dilindungi lock agar tidak bentrok dengan probing DirectShow).
            with _CAMERA_OPEN_LOCK:
                cap = cv2.VideoCapture(
                    cam_index,
                    cv2.CAP_DSHOW
                )

                # Fallback kalau DirectShow gagal.
                if not cap.isOpened():
                    print(
                        "[CAMERA] CAP_DSHOW gagal, "
                        "mencoba backend default"
                    )

                    cap.release()
                    cap = cv2.VideoCapture(cam_index)

            if not cap.isOpened():
                self._camera_status = (
                    "Kamera tidak dapat dibuka"
                )

                print(
                    f"[CAMERA] Gagal membuka "
                    f"kamera index {cam_index}"
                )
                return

            print(
                f"[CAMERA] Kamera {cam_index} berhasil dibuka"
            )

            # Meminta resolusi kamera yang realistis.
            cap.set(
                cv2.CAP_PROP_FRAME_WIDTH,
                self.preview_width
            )
            cap.set(
                cv2.CAP_PROP_FRAME_HEIGHT,
                self.preview_height
            )

            failures = 0

            while not stop_event.is_set():
                ret, frame = cap.read()

                if stop_event.is_set():
                    break

                if (
                    not ret
                    or frame is None
                    or frame.size == 0
                ):
                    failures += 1

                    print(
                        f"[CAMERA] Frame gagal dibaca "
                        f"({failures}/20)"
                    )

                    if failures >= 20:
                        self._camera_status = (
                            "Kamera tidak mengirim gambar"
                        )
                        break

                    stop_event.wait(0.1)
                    continue

                failures = 0

                frame = cv2.flip(frame, 1)

                frame = apply_filter(
                    frame,
                    self.current_filter
                )

                # Resize cepat dengan OpenCV di thread kamera sebelum konversi ke PIL
                frame_resized = self._resize_frame_bgr(frame)
                frame_rgb = cv2.cvtColor(frame_resized, cv2.COLOR_BGR2RGB)
                pil_image = Image.fromarray(frame_rgb)

                try:
                    if self._frame_queue.full():
                        self._frame_queue.get_nowait()

                    self._frame_queue.put_nowait(
                        pil_image
                    )

                except (queue.Empty, queue.Full):
                    pass

                self._camera_status = "●  Live Preview"

                stop_event.wait(0.035)

        except Exception:
            self._camera_status = "Kamera mengalami error"
            logging.exception(
                "Live preview kamera gagal"
            )

        finally:
            if cap is not None:
                cap.release()

            print(
                f"[CAMERA] Kamera {cam_index} dilepas"
            )

    def _poll_frame(self):
        self._poll_after = None
        if self._destroyed:
            return
        try:
            if self._displayed_status != self._camera_status:
                status = self._camera_status
                live = "Live Preview" in status
                status_color = GREEN if live else (ACCENT if "terputus" in status.lower() else ORANGE)
                display_txt = status if status.startswith("●") else f"●  {status}"
                self._status_label.configure(text=display_txt, text_color=status_color)
                self._displayed_status = status
                if not live:
                    self._clear_frame_queue()
                    self._show_camera_placeholder(status)
                else:
                    self.canvas.delete("all")
                    self._canvas_img_id = None
                    self.canvas.image = None
            try:
                pil_img = self._frame_queue.get_nowait()
                self._update_canvas(pil_img)
            except queue.Empty:
                pass
        except Exception:
            logging.exception("Gagal menampilkan live preview")
        finally:
            if not self._destroyed:
                delay = 250 if self._stop_event.is_set() else 35
                self._poll_after = self.after(delay, self._poll_frame)

    def _clear_frame_queue(self):
        while True:
            try:
                self._frame_queue.get_nowait()
            except queue.Empty:
                return

    def _show_camera_placeholder(self, status):
        if (
            self._destroyed
            or not self.winfo_exists()
        ):
            return

        self.canvas.delete("all")
        self._canvas_img_id = None
        self.canvas.image = None

        self.canvas.create_text(
            self.preview_width // 2,
            self.preview_height // 2 - 18,
            text="◉\n" + status,
            fill=FG_MUTED,
            font=("Segoe UI", 17, "bold"),
            justify="center"
        )

        self.canvas.create_text(
            self.preview_width // 2,
            self.preview_height // 2 + 55,
            text=(
                "Pastikan kamera tidak sedang digunakan "
                "oleh aplikasi lain"
            ),
            fill=FG_MUTED,
            font=("Segoe UI", 11)
        )

    def _update_canvas(self, pil_img):
        if (
            self._destroyed
            or not self.winfo_exists()
        ):
            return

        tk_img = ImageTk.PhotoImage(pil_img, master=self.canvas)
        self.canvas.image = tk_img
        cx = self.canvas.winfo_width() // 2
        cy = self.canvas.winfo_height() // 2

        if self._canvas_img_id is None or not self.canvas.type(self._canvas_img_id):
            self.canvas.delete("all")
            self._canvas_img_id = self.canvas.create_image(
                cx,
                cy,
                image=tk_img,
                anchor="center",
            )
        else:
            self.canvas.coords(self._canvas_img_id, cx, cy)
            self.canvas.itemconfigure(self._canvas_img_id, image=tk_img)

# ══════════════════════════════════════════════════════════════════
# Main App
# ══════════════════════════════════════════════════════════════════

class App(ctk.CTk):
    def __init__(self):
        super().__init__()

        # Pengaturan window utama
        self.title("FotoSkuy")
        self.geometry("1200x750")
        self.minsize(900, 600)
        self.configure(fg_color=BG_DARK)
        self._app_icon_photo = None
        self._apply_window_icon()

        # State dasar aplikasi
        self._closing = False
        self._session_active = False
        self._session_cancel = threading.Event()
        self._ui_queue = queue.Queue()
        self._ui_after = None
        self._session_frame_lock = threading.Lock()
        self._latest_session_frame = None
        self._selected_template = None
        self._selected_scale = 1
        self._upscale_window = None
        self._active_preview = None
        self._qr_window = None
        self._app_mode = "solo"
        self._together_page = None
        self._together_host_bar = None
        self.timer_var = ctk.StringVar(value="6")
        self.challenge_pose_var = ctk.BooleanVar(value=False)
        self.templates = []
        self.owner_name_var = ctk.StringVar(value="")
        self._template_cards = []

        # Shortcut dasar
        self.bind("<Escape>", self._handle_escape)
        self.bind("<F11>", self.toggle_fullscreen)
        self.bind("<space>", self._start_configured_session)
        self.current_page = None

        self.page_container = ctk.CTkFrame(
            self,
            fg_color="transparent"
        )

        self.page_container.pack(
            fill="both",
            expand=True
        )

        # Mulai pemroses antrean UI
        self._poll_ui_queue()

        # Halaman pertama
        self.show_home_page()

    def _apply_window_icon(self):
        """Pasang ikon rounded FotoSkuy pada titlebar, taskbar Windows, dan dialog anak."""
        assets_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")
        ico_path = os.path.join(assets_dir, "fotoskuy_icon.ico")
        png_path = os.path.join(assets_dir, "fotoskuy_icon.png")

        if os.path.isfile(ico_path):
            try:
                self.iconbitmap(ico_path)
            except Exception:
                pass
            if sys.platform == "win32":
                try:
                    self.wm_iconbitmap(default=ico_path)
                except Exception:
                    pass

        if os.path.isfile(png_path):
            try:
                with Image.open(png_path) as icon_img:
                    rgba = icon_img.convert("RGBA")
                self._app_icon_photo = ImageTk.PhotoImage(rgba, master=self)
                self.iconphoto(True, self._app_icon_photo)
            except Exception:
                pass

    def _handle_escape(self, event=None):
        active_preview = getattr(self, "_active_preview", None)
        if active_preview is not None and getattr(active_preview, "is_editing", False):
            active_preview.cancel_edit_mode()
            return

        if self._session_active:
            self._cancel_current_session()
            return

        # Pada layar Play Together Room, ESC membatalkan capture atau kembali ke preview template.
        together_page = getattr(self, "_together_page", None)
        if together_page is not None and not getattr(together_page, "_destroyed", True):
            if getattr(together_page, "_capturing", False):
                together_page.cancel_capture()
                return
            together_page._handle_back()
            return

        # Pada layar persiapan foto, ESC berfungsi sebagai tombol Kembali.
        back_button = getattr(self, "back_button", None)
        try:
            if back_button is not None and back_button.winfo_exists():
                self.back_to_template_preview()
                return
        except tk.TclError:
            pass

        self.attributes("-fullscreen", False)

    def _cancel_current_session(self):
        if not self._session_active or self._closing:
            return
        self._session_cancel.set()
        if hasattr(self, "cancel_session_button"):
            self.cancel_session_button.configure(state="disabled")
        if hasattr(self, "status_label"):
            self.status_label.configure(text="⏳ Membatalkan sesi...", text_color=ORANGE)

        # Jika window pilihan upscale sedang terbuka, tutup dengan aman
        if self._upscale_window is not None and self._upscale_window.winfo_exists():
            try:
                self._upscale_window._handle_close()
            except Exception:
                pass

    def toggle_fullscreen(self, event=None):
        fullscreen_now = self.attributes("-fullscreen")
        self.attributes("-fullscreen", not fullscreen_now)

    def start_selected_template(self, template_data):
        self._selected_template = template_data

        if self._app_mode == "together":
            self.show_together_room_page(template_data)
            return

        # Hapus halaman preview.
        self.clear_screen()

        # Hapus container navigasi Home/Template/Preview.
        if (
            hasattr(self, "page_container")
            and self.page_container.winfo_exists()
        ):
            self.page_container.destroy()

        # Bangun komponen yang dibutuhkan sesi kamera.
        self._prepare_photo_interface()

        template_name = template_data.get(
            "name",
            "Template"
        )

        if hasattr(self, "capture_status"):
            self.capture_status.configure(
                text=(
                    f"{template_name}\n\n"
                    "Atur timer di panel kanan, lalu klik Mulai Sesi Foto."
                )
            )

        # Jangan mulai otomatis. Pengguna diberi waktu mengatur timer.
        if hasattr(self, "start_session_button"):
            self.start_session_button.configure(state="normal")
        if hasattr(self, "timer_entry"):
            self.timer_entry.focus_set()
            self.timer_entry.select_range(0, "end")

    def back_to_template_preview(self):
        """Kembali dari layar persiapan foto ke preview template terpilih."""
        if getattr(self, "_session_active", False):
            self._session_cancel.set()
            self._finish_session_ui()
        if self._closing:
            return

        if self._session_active:
            messagebox.showwarning(
                "Sesi Masih Berjalan",
                "Batalkan atau selesaikan sesi foto terlebih dahulu.",
            )
            return

        selected_template = self._selected_template

        # Hentikan kamera sebelum widget layar foto dihancurkan.
        live_cam = getattr(self, "live_cam", None)
        if live_cam is not None:
            try:
                live_cam.stop()
            except Exception:
                logging.exception("Gagal menghentikan kamera saat kembali")

        # Root memakai grid pada layar foto. Hapus semua widget grid terlebih dahulu
        # sebelum kembali memakai pack untuk page_container.
        for widget in list(self.winfo_children()):
            try:
                widget.destroy()
            except tk.TclError:
                pass

        self.current_page = None
        self.page_container = ctk.CTkFrame(self, fg_color="transparent")
        self.page_container.pack(fill="both", expand=True)

        if selected_template is not None:
            self.show_template_preview_page(selected_template)
        else:
            self.show_template_page()

    def _prepare_photo_interface(self):
        self.configure(fg_color=BG_DARK)

        self.grid_rowconfigure(0, weight=0)
        self.grid_rowconfigure(1, weight=1)
        self.grid_rowconfigure(2, weight=0)

        self.grid_columnconfigure(0, weight=1)
        self.grid_columnconfigure(
            1,
            weight=0,
            minsize=370
        )

        self._build_header()

        self.capture_area = ctk.CTkFrame(
            self,
            fg_color=BG_DARK,
            corner_radius=0,
            border_width=0
        )
        self.capture_area.grid(
            row=1,
            column=0,
            padx=(16, 8),
            pady=(10, 10),
            sticky="nsew"
        )

        self.capture_area.grid_rowconfigure(
            0,
            weight=1
        )
        self.capture_area.grid_columnconfigure(
            0,
            weight=1
        )

        self.live_cam = LiveCamSidebar(
            self.capture_area,
            show_filter_button=False,
            fill_parent=True
        )
        self.live_cam.grid(
            row=0,
            column=0,
            sticky="nsew"
        )

        self._build_sidebar()
        self._build_footer()

        # Bila daftar kamera sudah di-cache, langsung mulai live preview.
        # Jika sedang probing di background (_build_header), _apply_cams akan memanggil
        # _start_live_cam sekali saja setelah probing DirectShow selesai.
        if not getattr(self, "_camera_probe_pending", False):
            self.after(
                180,
                self._start_live_cam
            )

    def clear_screen(self, exclude=None):
        self._session_cancel.set()
        self._session_active = False

        # Tutup overlay Upscale / Preview / QR bila masih terbuka saat berpindah halaman
        upscale_win = getattr(self, "_upscale_window", None)
        self._upscale_window = None
        if upscale_win is not None:
            try:
                if upscale_win.winfo_exists():
                    upscale_win.destroy()
            except Exception:
                pass

        qr_win = getattr(self, "_qr_window", None)
        self._qr_window = None
        if qr_win is not None:
            try:
                if qr_win.winfo_exists():
                    qr_win.destroy()
            except Exception:
                pass

        active_preview = getattr(self, "_active_preview", None)
        self._active_preview = None
        if active_preview is not None:
            try:
                root = getattr(active_preview, "root", None)
                if root is not None and root.winfo_exists():
                    root.destroy()
            except Exception:
                pass

        if self._together_page is not None:
            try:
                self._together_page.cleanup(blocking=False)
            except Exception:
                logging.exception("Gagal membersihkan Play Together room")
            self._together_page = None

        host_bar = getattr(self, "_together_host_bar", None)
        self._together_host_bar = None
        self.together_host_entry = None
        if host_bar is not None:
            try:
                if host_bar.winfo_exists():
                    host_bar.destroy()
            except Exception:
                pass

        if self.current_page is not None and self.current_page is not exclude:
            try:
                if self.current_page.winfo_exists():
                    self.current_page.destroy()
            except Exception:
                pass
            self.current_page = None

        # Pastikan tidak ada widget tersisa di page_container
        if hasattr(self, "page_container"):
            try:
                if self.page_container.winfo_exists():
                    for child in list(self.page_container.winfo_children()):
                        if child is exclude:
                            continue
                        try:
                            child.destroy()
                        except tk.TclError:
                            pass
            except tk.TclError:
                pass

    def start_solo_mode(self):
        self._app_mode = "solo"
        self.show_template_page()

    def start_together_mode(self):
        self._app_mode = "together"
        self.show_template_page()

    def show_home_page(self):
        self.clear_screen()

        self.current_page = HomePage(
            self.page_container,
            on_solo=self.start_solo_mode,
            on_together=self.start_together_mode,
        )

        self.current_page.pack(
            fill="both",
            expand=True
        )

    def show_template_page(self):
        self.clear_screen()

        templates = self._load_templates()

        self.current_page = TemplatePage(
            self.page_container,
            templates=templates,
            on_back=self.show_home_page,
            on_select=self.show_template_preview_page,
            mode=self._app_mode,
            on_create=self.show_template_setup_page,
        )

        self.current_page.pack(
            fill="both",
            expand=True
        )

    def show_template_setup_page(self):
        self.clear_screen()

        self.current_page = TemplateSetupPage(
            self.page_container,
            on_back=self.show_template_page,
            on_continue=self.handle_template_setup
        )

        self.current_page.pack(
            fill="both",
            expand=True
        )

    def handle_template_setup(self, setup_data):
        if setup_data.get("editor_mode") == "paint":
            self.show_template_paint_page(setup_data)
        else:
            self.show_template_upload_page(setup_data)

    def show_template_paint_page(self, setup_data):
        try:
            new_page = TemplatePaintPage(
                self.page_container,
                setup_data=setup_data,
                on_back=self.show_template_setup_page,
                on_continue=self.handle_template_paint
            )

        except Exception as error:
            logging.exception(
                "Gagal membuka halaman paint template"
            )

            messagebox.showerror(
                "Halaman paint gagal dibuka",
                f"Terjadi error saat membuka halaman paint.\n\n"
                f"{error}"
            )
            return

        self.clear_screen(exclude=new_page)

        self.current_page = new_page

        self.current_page.pack(
            fill="both",
            expand=True
        )

    def handle_template_paint(self, editor_data):
        self.show_template_slot_editor(
            editor_data
        )

    def show_template_upload_page(self, setup_data):
        try:
            new_page = TemplateUploadPage(
                self.page_container,
                setup_data=setup_data,
                on_back=self.show_template_setup_page,
                on_continue=self.handle_template_upload
            )

        except Exception as error:
            logging.exception(
                "Gagal membuka halaman upload template"
            )

            messagebox.showerror(
                "Halaman upload gagal dibuka",
                f"Terjadi error saat membuka halaman upload.\n\n"
                f"{error}"
            )
            return

        self.clear_screen(exclude=new_page)

        self.current_page = new_page

        self.current_page.pack(
            fill="both",
            expand=True
        )

    def handle_template_upload(self, editor_data):
        self.show_template_slot_editor(
            editor_data
        )
    
    def show_template_preview_page(self, template_data):
        self.clear_screen()

        self.current_page = TemplatePreviewPage(
            self.page_container,
            template_data=template_data,
            on_back=self.show_template_page,
            on_use=self.start_selected_template,
            mode=self._app_mode,
        )

        self.current_page.pack(
            fill="both",
            expand=True
        )

    def show_together_room_page(self, template_data):
      self.clear_screen()

      if not hasattr(self, "page_container") or not self.page_container.winfo_exists():
          self.page_container = ctk.CTkFrame(self, fg_color="transparent")
          self.page_container.pack(fill="both", expand=True)

      # Bar input Nama Host ringkas di bagian atas layar Play Together
      host_bar = ctk.CTkFrame(self.page_container, fg_color=BG_DARK, corner_radius=0, height=40)
      host_bar.pack(fill="x", side="top")
      self._together_host_bar = host_bar
      ctk.CTkLabel(
          host_bar,
          text="Nama Host (opsional):",
          font=("Segoe UI", 11, "bold"),
          text_color=FG_SOFT,
      ).pack(side="left", padx=(20, 8), pady=7)
      self.together_host_entry = ctk.CTkEntry(
          host_bar,
          textvariable=self.owner_name_var,
          placeholder_text="guest",
          width=210,
          height=28,
          corner_radius=8,
          fg_color=BG_INPUT,
          border_width=1,
          border_color=BORDER,
          text_color=FG_TEXT,
          placeholder_text_color=FG_MUTED,
          font=("Segoe UI", 11),
      )
      self.together_host_entry.pack(side="left", pady=6)
      self.together_host_entry.bind(
          "<KeyRelease>",
          lambda _e: self._together_page.room.set_host_name(self._get_owner_name())
          if getattr(self, "_together_page", None)
          else None,
      )

      self._together_page = TogetherRoomPage(
          self.page_container,
          template_data=template_data,
          on_back=lambda: self.show_template_preview_page(template_data),
          on_session_complete=self._on_together_capture_complete,
      )
      self.current_page = self._together_page
      self.current_page.pack(fill="both", expand=True)
      # [PINDAH KE SINI] Sinkronkan nama host SETELAH TogetherRoomPage selesai dibuat
      self._together_page.room.set_host_name(self._get_owner_name())

    def show_template_slot_editor(self, editor_data):
        back_handler = (
            self.show_template_paint_page
            if editor_data.get("editor_mode") == "paint"
            else self.show_template_upload_page
        )
        try:
            new_page = TemplateSlotEditorPage(
                self.page_container,
                editor_data=editor_data,
                on_back=back_handler,
                on_saved=self.show_template_page
            )

        except Exception as error:
            logging.exception(
                "Gagal membuka editor slot"
            )

            messagebox.showerror(
                "Editor slot gagal dibuka",
                f"Terjadi error saat membuka editor slot.\n\n"
                f"{error}"
            )
            return

        self.clear_screen(exclude=new_page)

        self.current_page = new_page

        self.current_page.pack(
            fill="both",
            expand=True
        )

    def _set_status_safe(self, text: str, color: str | None = None):
        if hasattr(self, "status_label"):
            try:
                if self.status_label.winfo_exists():
                    if color is not None:
                        self.status_label.configure(text=text, text_color=color)
                    else:
                        self.status_label.configure(text=text)
            except tk.TclError:
                pass
        together_page = getattr(self, "_together_page", None)
        if together_page is not None and not getattr(together_page, "_destroyed", True):
            try:
                if together_page.status_lbl.winfo_exists():
                    if color is not None:
                        together_page.status_lbl.configure(text=text, text_color=color)
                    else:
                        together_page.status_lbl.configure(text=text)
            except tk.TclError:
                pass

    def _on_together_capture_complete(
        self,
        captured_photos,
        motion_clips,
        timer_seconds,
        filter_idx,
        camera_index,
        together_page,
    ):
        try:
            self._session_active = True
            self._session_cancel.clear()
            engine = PhotoBoothEngine(
                together_page.template_data,
                camera_index=camera_index,
                cancel_event=self._session_cancel,
                timer_seconds=timer_seconds,
            )
            engine.filter_idx = filter_idx
            engine.is_together = True
            engine.together_room = together_page.room
            engine.together_page = together_page
            engine.photos = list(captured_photos)
            engine.motion_clips = list(motion_clips)
            # Gunakan penuh bidang foto split-2 agar sisi Host & Guest tidak terpotong.
            engine.photo_boxes = [
                (0, 0, img.shape[1], img.shape[0]) for img in engine.photos
            ]
            engine.save_raw_photos(suffix="raw")
            self._open_upscale_window(engine)
        except Exception as exc:
            logging.exception("Gagal melanjutkan sesi Play Together")
            self._session_active = False
            messagebox.showerror(
                "Sesi Play Together Gagal",
                f"Tidak dapat melanjutkan ke tahap template:\n{exc}",
            )
            if together_page is not None and not getattr(together_page, "_destroyed", True):
                together_page.reset_room_for_retake()

    def _run_on_ui(self, callback, *args):
        if not self._closing:
            self._ui_queue.put((callback, args))

    def _poll_ui_queue(self):
        processed = 0
        try:
            while not self._closing and processed < 8:
                callback, args = self._ui_queue.get_nowait()
                processed += 1
                try:
                    callback(*args)
                except Exception:
                    logging.exception("Callback UI gagal")
                    if self._session_active and not self._closing:
                        self._finish_session_ui()
        except queue.Empty:
            pass

        latest_frame = None
        with self._session_frame_lock:
            if self._latest_session_frame is not None:
                latest_frame = self._latest_session_frame
                self._latest_session_frame = None
        if latest_frame is not None and not self._closing:
            self._display_session_frame(latest_frame)

        if not self._closing:
            # Hindari update_idletasks() tanpa henti saat idle agar UI tidak lag/stutter
            if latest_frame is not None:
                self.update_idletasks()
            interval_ms = 25 if (self._session_active or processed > 0 or latest_frame is not None) else 85
            self._ui_after = self.after(interval_ms, self._poll_ui_queue)

    # ── Layout builders ─────────────────────────────────────────

    def _build_header(self):
        header_h = 66
        header = tk.Canvas(
            self,
            bg=BG_MID,
            height=header_h,
            highlightthickness=0,
            bd=0,
        )
        header.grid(row=0, column=0, columnspan=2, sticky="ew")
        self._studio_header_canvas = header
        self._studio_header_bg_tk = None
        self._studio_header_after = None
        self._studio_header_last_w = 0

        self.back_button = ctk.CTkButton(
            header,
            text="←  Kembali",
            command=self.back_to_template_preview,
            width=114,
            height=36,
            corner_radius=10,
            bg_color=BG_MID,
            fg_color=BG_SURFACE,
            hover_color=BG_SURFACE_HOVER,
            border_width=1,
            border_color=BORDER,
            text_color=FG_TEXT,
            font=("Segoe UI", 11, "bold"),
        )

        # Judul studio bersih tanpa bingkai ganda
        brand = ctk.CTkFrame(
            header,
            bg_color=BG_MID,
            fg_color=BG_MID,
            corner_radius=0,
        )
        ctk.CTkLabel(
            brand,
            text="SOLO STUDIO",
            font=("Segoe UI", 9, "bold"),
            text_color=CYAN,
        ).pack(anchor="w")
        ctk.CTkLabel(
            brand,
            text="FotoSkuy Photobooth",
            font=("Segoe UI", 16, "bold"),
            text_color=FG_TEXT,
        ).pack(anchor="w")

        # Pemilih kamera & pintasan rapi di kanan
        right_box = ctk.CTkFrame(header, bg_color=BG_MID, fg_color=BG_MID, corner_radius=10)
        ctk.CTkLabel(
            right_box,
            text="Kamera",
            font=("Segoe UI", 11, "bold"),
            text_color=FG_MUTED,
        ).pack(side="left", padx=(6, 8), pady=4)

        # Gunakan cache daftar kamera agar masuk Photo Studio instan tanpa freeze probing DirectShow
        cached_cams = getattr(self, "_cached_cameras", None)
        self.cameras = list(cached_cams) if cached_cams else ["Camera 0"]
        self.camera_var = ctk.StringVar(
            value=self.cameras[0] if self.cameras else "Camera 0"
        )
        self.camera_combo = ctk.CTkComboBox(
            right_box,
            values=self.cameras,
            variable=self.camera_var,
            width=176,
            height=34,
            state="readonly",
            font=("Segoe UI", 11, "bold"),
            fg_color=BG_INPUT,
            border_color=BORDER,
            border_width=1,
            button_color=BLUE,
            button_hover_color=BLUE_HOVER,
            dropdown_fg_color=BG_CARD,
            dropdown_hover_color=BG_SURFACE_HOVER,
            dropdown_text_color=FG_TEXT,
            text_color=FG_TEXT,
            corner_radius=10,
            command=self._on_camera_change,
        )
        self.camera_combo.pack(side="left", pady=4)

        self._camera_probe_pending = cached_cams is None
        if cached_cams is None:
            def _probe_cameras_bg():
                try:
                    with _CAMERA_OPEN_LOCK:
                        found = list_available_cameras()
                except Exception:
                    found = ["Camera 0 (Default)"]
                self._cached_cameras = found

                def _apply_cams():
                    self._camera_probe_pending = False
                    if getattr(self, "_closing", False):
                        return
                    self.cameras = list(found)
                    combo = getattr(self, "camera_combo", None)
                    if combo is not None:
                        try:
                            if combo.winfo_exists():
                                combo.configure(values=self.cameras)
                                if self.camera_var.get() not in self.cameras and self.cameras:
                                    self.camera_var.set(self.cameras[0])
                        except tk.TclError:
                            pass
                    if not self._session_active and hasattr(self, "live_cam"):
                        try:
                            if self.live_cam.winfo_exists():
                                self._start_live_cam()
                        except tk.TclError:
                            pass

                self._run_on_ui(_apply_cams)

            threading.Thread(target=_probe_cameras_bg, daemon=True).start()

        ctk.CTkLabel(
            right_box,
            text="ESC Kembali  •  F11 Fullscreen",
            font=("Segoe UI", 10),
            text_color=FG_MUTED,
        ).pack(side="left", padx=(14, 6))

        def _render_studio_header():
            self._studio_header_after = None
            try:
                if not header.winfo_exists():
                    return
            except tk.TclError:
                return
            w = max(header.winfo_width(), 1)
            if w < 120:
                w = 1200
            if abs(w - self._studio_header_last_w) < 8 and self._studio_header_bg_tk is not None:
                return
            self._studio_header_last_w = w
            self._studio_header_bg_tk = ImageTk.PhotoImage(
                render_wave_strip(w, header_h, style="header_studio"),
                master=header,
            )
            header.delete("all")
            header.create_image(0, 0, anchor="nw", image=self._studio_header_bg_tk)
            back_w = max(116, self.back_button.winfo_reqwidth())
            header.create_window(18, header_h // 2, window=self.back_button, anchor="w")
            div_x = 18 + back_w + 14
            header.create_line(div_x, 18, div_x, header_h - 18, fill=BORDER, width=1)
            header.create_window(div_x + 16, header_h // 2, window=brand, anchor="w")
            if w >= 1100:
                right_w = max(430, right_box.winfo_reqwidth())
                steps_cx = (div_x + 215 + (w - right_w - 28)) // 2
                draw_step_pills(header, steps_cx, header_h // 2, active_step=3)
            header.create_window(w - 18, header_h // 2, window=right_box, anchor="e")

        def _on_header_cfg(_event=None):
            if self._studio_header_after is not None:
                try:
                    self.after_cancel(self._studio_header_after)
                except tk.TclError:
                    pass
            self._studio_header_after = self.after(60, _render_studio_header)

        header.bind("<Configure>", _on_header_cfg)
        self.after(10, _render_studio_header)

    # ── Sidebar ─────────────────────────────────────────────────

    def _build_sidebar(self):
        self.sidebar = ctk.CTkFrame(
            self,
            fg_color=BG_MID,
            corner_radius=16,
            border_width=1,
            border_color=BORDER,
            width=352,
        )
        self.sidebar.grid(row=1, column=1, padx=(6, 16), pady=(10, 10), sticky="nsew")
        self.sidebar.grid_propagate(False)

        self.sidebar_default_frame = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        self.sidebar_default_frame.pack(fill="both", expand=True, padx=4, pady=6)

        sidebar_scroll = ctk.CTkScrollableFrame(
            self.sidebar_default_frame,
            fg_color="transparent",
            corner_radius=12,
            scrollbar_fg_color=BG_MID,
            scrollbar_button_color=BORDER,
            scrollbar_button_hover_color=BLUE,
        )
        sidebar_scroll.pack(fill="both", expand=True)
        bind_smooth_scroll(sidebar_scroll, orientation="vertical", speed=1.1)

        heading_font = get_heading_font()
        ui_font = get_ui_font()

        head_row = ctk.CTkFrame(sidebar_scroll, fg_color="transparent")
        head_row.pack(fill="x", padx=12, pady=(8, 10))
<<<<<<< HEAD
        head_left = ctk.CTkFrame(head_row, fg_color="transparent")
        head_left.pack(side="left", fill="x", expand=True)
        ctk.CTkLabel(
            head_left,
            text="YOUR STUDIO",
            font=(ui_font, 10, "bold"),
            text_color=CYAN,
        ).pack(anchor="w")
        ctk.CTkLabel(
            head_left,
            text="Preview & controls",
            font=(heading_font, 18, "bold"),
            text_color=FG_TEXT,
        ).pack(anchor="w")
        ctk.CTkLabel(
            head_row,
            text="✦",
            font=(ui_font, 22, "bold"),
            text_color=YELLOW,
        ).pack(side="right", padx=(4, 2))

        # ── Timer 2–10 detik: Quick-Select Pills (3s, 5s, 8s) + Stepper (- / +) ──
        timer_card = ctk.CTkFrame(
=======
        ctk.CTkLabel(
            head_row,
            text="KONTROL STUDIO",
            font=("Segoe UI", 10, "bold"),
            text_color=CYAN,
        ).pack(anchor="w")
        ctk.CTkLabel(
            head_row,
            text="Pengaturan Sesi",
            font=("Segoe UI", 17, "bold"),
            text_color=FG_TEXT,
        ).pack(anchor="w")

        # Banner ringkas template aktif agar terasa menyatu & hidup
        sel_tmpl = getattr(self, "_selected_template", None)
        if isinstance(sel_tmpl, dict):
            tpl_name = sel_tmpl.get("name", "Template")
            slots_val = sel_tmpl.get("layout") or sel_tmpl.get("slots") or []
            shot_cnt = len(slots_val) if isinstance(slots_val, list) and slots_val else int(sel_tmpl.get("photo_count", 4) or 4)
            tpl_banner = ctk.CTkFrame(
                sidebar_scroll,
                fg_color=BG_CARD,
                corner_radius=12,
                border_width=1,
                border_color=BORDER,
            )
            tpl_banner.pack(padx=10, pady=(0, 10), fill="x")
            ctk.CTkFrame(
                tpl_banner,
                fg_color=BLUE,
                width=4,
                corner_radius=2,
            ).pack(side="left", fill="y", padx=(10, 10), pady=10)
            tpl_txt = ctk.CTkFrame(tpl_banner, fg_color="transparent")
            tpl_txt.pack(side="left", fill="both", expand=True, pady=8, padx=(0, 10))
            ctk.CTkLabel(
                tpl_txt,
                text="TEMPLATE AKTIF",
                font=("Segoe UI", 9, "bold"),
                text_color=CYAN,
            ).pack(anchor="w")
            ctk.CTkLabel(
                tpl_txt,
                text=f"{tpl_name}  •  {shot_cnt} Foto",
                font=("Segoe UI", 12, "bold"),
                text_color=FG_TEXT,
                anchor="w",
            ).pack(anchor="w")

        # Satu kartu pengaturan terpadu (Timer, Nama, Challenge Pose) agar tampilan lapang & simpel
        settings_card = ctk.CTkFrame(
>>>>>>> 2ea9b28ebfcba275ca05cc99dd84fc8ae4f8ea00
            sidebar_scroll,
            fg_color=BG_CARD,
            corner_radius=14,
            border_width=1,
            border_color=BORDER,
        )
<<<<<<< HEAD
        timer_card.pack(padx=10, pady=(0, 10), fill="x")
        ctk.CTkLabel(
            timer_card,
            text="⏱  Timer sebelum foto",
            font=(heading_font, 12, "bold"),
            text_color=FG_TEXT,
        ).pack(anchor="w", padx=14, pady=(10, 2))
        ctk.CTkLabel(
            timer_card,
            text="Pilih cepat atau atur 2–10 detik",
            font=(ui_font, 10),
            text_color=FG_MUTED,
        ).pack(anchor="w", padx=14, pady=(0, 8))

        preset_row = ctk.CTkFrame(timer_card, fg_color="transparent")
        preset_row.pack(padx=12, pady=(0, 8), fill="x")
        self._timer_preset_buttons: dict[int, ctk.CTkButton] = {}
        for sec in (3, 5, 8):
            pbtn = ctk.CTkButton(
                preset_row,
                text=f"{sec}s",
                height=30,
                corner_radius=15,
                font=(ui_font, 11, "bold"),
                border_width=1,
                command=lambda s=sec: self._set_timer_seconds(s),
            )
            pbtn.pack(side="left", expand=True, fill="x", padx=3)
            self._timer_preset_buttons[sec] = pbtn

        timer_control = ctk.CTkFrame(timer_card, fg_color="transparent")
        timer_control.pack(padx=12, pady=(0, 12), fill="x")
        self.timer_minus_btn = ctk.CTkButton(
            timer_control,
            text="−",
            width=40,
            height=36,
            corner_radius=12,
            fg_color=BG_SURFACE,
            hover_color=BG_SURFACE_HOVER,
            border_width=1,
            border_color=BORDER,
            text_color=FG_TEXT,
            font=(ui_font, 16, "bold"),
            command=lambda: self._step_timer(-1),
        )
        self.timer_minus_btn.pack(side="left", padx=(0, 6))

        validate_timer = (self.register(self._validate_timer_keystroke), "%P")
        self.timer_entry = ctk.CTkEntry(
            timer_control, textvariable=self.timer_var, height=36, justify="center",
            placeholder_text="2-10", font=(heading_font, 14, "bold"),
            text_color=FG_TEXT, fg_color=BG_INPUT, border_color=BORDER,
            corner_radius=12, validate="key", validatecommand=validate_timer,
        )
        self.timer_entry.pack(side="left", fill="x", expand=True)
        self.timer_entry.bind("<Return>", self._normalize_timer_input)
        self.timer_entry.bind("<FocusOut>", self._normalize_timer_input)
        self.timer_entry.bind("<KeyRelease>", lambda _e: self._sync_timer_pills())

        self.timer_plus_btn = ctk.CTkButton(
            timer_control,
            text="+",
            width=40,
            height=36,
            corner_radius=12,
            fg_color=BG_SURFACE,
            hover_color=BG_SURFACE_HOVER,
            border_width=1,
            border_color=BORDER,
            text_color=FG_TEXT,
            font=(ui_font, 16, "bold"),
            command=lambda: self._step_timer(1),
        )
        self.timer_plus_btn.pack(side="left", padx=(6, 8))

        ctk.CTkLabel(
            timer_control,
            text="detik",
            width=36,
            font=(ui_font, 11, "bold"),
            text_color=FG_SOFT,
        ).pack(side="left")
        self._sync_timer_pills()

        name_card = ctk.CTkFrame(
            sidebar_scroll,
            fg_color=BG_CARD,
            corner_radius=16,
            border_width=1,
            border_color=BORDER,
        )
        name_card.pack(padx=10, pady=(0, 10), fill="x")
        ctk.CTkLabel(
            name_card,
            text="👤  Nama (opsional)",
            font=(heading_font, 12, "bold"),
            text_color=FG_TEXT,
=======
        settings_card.pack(padx=10, pady=(0, 12), fill="x")

        # Baris 1: Timer manual 2-10 detik + preset cepat
        timer_row = ctk.CTkFrame(settings_card, fg_color="transparent")
        timer_row.pack(fill="x", padx=14, pady=(14, 8))
        timer_lbl_col = ctk.CTkFrame(timer_row, fg_color="transparent")
        timer_lbl_col.pack(side="left", fill="x", expand=True)
        ctk.CTkLabel(
            timer_lbl_col,
            text="Timer Hitung Mundur",
            font=("Segoe UI", 12, "bold"),
            text_color=FG_TEXT,
        ).pack(anchor="w")
        ctk.CTkLabel(
            timer_lbl_col,
            text="2 sampai 10 detik",
            font=("Segoe UI", 10),
            text_color=FG_MUTED,
        ).pack(anchor="w")

        validate_timer = (self.register(self._validate_timer_keystroke), "%P")
        timer_right = ctk.CTkFrame(timer_row, fg_color="transparent")
        timer_right.pack(side="right")
        self.timer_entry = ctk.CTkEntry(
            timer_right,
            textvariable=self.timer_var,
            width=60,
            height=34,
            justify="center",
            placeholder_text="2-10",
            font=("Segoe UI", 13, "bold"),
            text_color=FG_TEXT,
            fg_color=BG_INPUT,
            border_width=1,
            border_color=BORDER,
            corner_radius=10,
            validate="key",
            validatecommand=validate_timer,
        )
        self.timer_entry.pack(side="left")
        self.timer_entry.bind("<Return>", self._normalize_timer_input)
        self.timer_entry.bind("<FocusOut>", self._normalize_timer_input)
        ctk.CTkLabel(
            timer_right,
            text="dtk",
            font=("Segoe UI", 11),
            text_color=FG_MUTED,
        ).pack(side="left", padx=(6, 0))

        # Chip preset timer cepat (3s / 5s / 8s)
        preset_row = ctk.CTkFrame(settings_card, fg_color="transparent")
        preset_row.pack(fill="x", padx=14, pady=(0, 10))
        preset_btns = {}

        def _sync_preset_chips(*_args):
            cur = str(self.timer_var.get()).strip()
            for v_str, pbtn in preset_btns.items():
                active = cur == v_str
                try:
                    pbtn.configure(
                        fg_color=BLUE if active else BG_SURFACE,
                        hover_color=BLUE_HOVER if active else BG_SURFACE_HOVER,
                        border_color=CYAN if active else BORDER,
                        text_color=FG_TEXT if active else FG_SOFT,
                    )
                except tk.TclError:
                    pass

        for idx_p, val_s in enumerate(("3", "5", "8")):
            pbtn = ctk.CTkButton(
                preset_row,
                text=f"{val_s} dtk",
                height=26,
                corner_radius=8,
                border_width=1,
                font=("Segoe UI", 10, "bold"),
                command=lambda v=val_s: (self.timer_var.set(v), _sync_preset_chips()),
            )
            pbtn.pack(side="left", fill="x", expand=True, padx=(0, 6) if idx_p < 2 else 0)
            preset_btns[val_s] = pbtn
        _sync_preset_chips()
        self.timer_entry.bind("<KeyRelease>", _sync_preset_chips, add="+")

        ctk.CTkFrame(settings_card, fg_color=BORDER, height=1).pack(fill="x", padx=14, pady=2)

        # Baris 2: Nama opsional
        if not hasattr(self, "owner_name_var"):
            self.owner_name_var = ctk.StringVar(value="")
        ctk.CTkLabel(
            settings_card,
            text="Nama (opsional)",
            font=("Segoe UI", 12, "bold"),
            text_color=FG_TEXT,
>>>>>>> 2ea9b28ebfcba275ca05cc99dd84fc8ae4f8ea00
        ).pack(anchor="w", padx=14, pady=(10, 6))
        self.owner_name_entry = ctk.CTkEntry(
            settings_card,
            textvariable=self.owner_name_var,
            height=36,
            placeholder_text="guest",
            font=(ui_font, 12),
            text_color=FG_TEXT,
            placeholder_text_color=FG_MUTED,
            fg_color=BG_INPUT,
<<<<<<< HEAD
            border_color=BORDER,
            corner_radius=12,
        )
        self.owner_name_entry.pack(padx=12, pady=(0, 12), fill="x")

        challenge_card = ctk.CTkFrame(
            sidebar_scroll,
            fg_color=BG_CARD,
            corner_radius=16,
=======
>>>>>>> 2ea9b28ebfcba275ca05cc99dd84fc8ae4f8ea00
            border_width=1,
            border_color=BORDER,
            corner_radius=10,
        )
<<<<<<< HEAD
        challenge_card.pack(padx=10, pady=(0, 14), fill="x")

        ctk.CTkLabel(
            challenge_card,
            text="🏆  Challenge Pose",
            font=(heading_font, 12, "bold"),
            text_color=FG_TEXT,
        ).pack(anchor="w", padx=14, pady=(10, 6))
=======
        self.owner_name_entry.pack(padx=14, pady=(0, 12), fill="x")

        ctk.CTkFrame(settings_card, fg_color=BORDER, height=1).pack(fill="x", padx=14, pady=2)
>>>>>>> 2ea9b28ebfcba275ca05cc99dd84fc8ae4f8ea00

        # Baris 3: Challenge Pose
        ctk.CTkCheckBox(
            settings_card,
            text="Aktifkan Challenge Pose acak",
            variable=self.challenge_pose_var,
<<<<<<< HEAD
            fg_color=GREEN,
            hover_color=GREEN_HOVER,
            border_color=BORDER_GLOW,
            checkmark_color=EMERALD_TEXT,
            text_color=FG_SOFT,
            font=(ui_font, 11, "bold"),
        ).pack(anchor="w", padx=14, pady=(0, 12))

        # ── Hierarki CTA: Mulai Sesi paling dominan, lalu aksi sekunder ──
=======
            fg_color=BLUE,
            hover_color=BLUE_HOVER,
            border_color=BORDER,
            checkmark_color=FG_TEXT,
            text_color=FG_SOFT,
            font=("Segoe UI", 12),
        ).pack(anchor="w", padx=14, pady=(12, 14))

        # Aksi Utama — Biru Studio Dominan
>>>>>>> 2ea9b28ebfcba275ca05cc99dd84fc8ae4f8ea00
        self.start_session_button = ctk.CTkButton(
            sidebar_scroll,
            text="Mulai Sesi Foto",
            command=self._start_configured_session,
<<<<<<< HEAD
            fg_color=GREEN,
            hover_color=GREEN_HOVER,
            text_color=EMERALD_TEXT,
            font=(heading_font, 14, "bold"),
            height=48,
            corner_radius=24,
            state="normal",
        )
        self.start_session_button.pack(padx=10, pady=(0, 10), fill="x")

        self.cancel_session_button = ctk.CTkButton(
            sidebar_scroll,
            text="✕  Batalkan Sesi",
            command=self._cancel_current_session,
            fg_color=PINK_DISABLED_BG,
            hover_color=ACCENT_HOVER,
            text_color=PINK_DISABLED_TEXT,
            font=(ui_font, 11, "bold"),
            height=36,
            corner_radius=18,
            state="disabled",
        )
        self.cancel_session_button.pack(padx=10, pady=(0, 7), fill="x")
=======
            fg_color=BLUE,
            hover_color=BLUE_HOVER,
            text_color=FG_TEXT,
            font=("Segoe UI", 13, "bold"),
            height=46,
            corner_radius=12,
            state="normal",
        )
        self.start_session_button.pack(padx=10, pady=(0, 8), fill="x")
>>>>>>> 2ea9b28ebfcba275ca05cc99dd84fc8ae4f8ea00

        self.edit_photo_button = ctk.CTkButton(
            sidebar_scroll,
            text="Edit Hasil Foto",
            command=self._enter_photo_edit_mode,
            fg_color=BG_SURFACE,
            hover_color=BG_SURFACE_HOVER,
            border_width=1,
            border_color=BORDER,
            text_color=FG_MUTED,
<<<<<<< HEAD
            font=(ui_font, 11, "bold"),
            height=36,
            corner_radius=18,
            state="disabled",
        )
        self.edit_photo_button.pack(padx=10, pady=(0, 12), fill="x")
=======
            font=("Segoe UI", 12, "bold"),
            height=40,
            corner_radius=10,
            state="disabled",
        )
        self.edit_photo_button.pack(padx=10, pady=(0, 8), fill="x")
>>>>>>> 2ea9b28ebfcba275ca05cc99dd84fc8ae4f8ea00

        self.cancel_session_button = ctk.CTkButton(
            sidebar_scroll,
            text="Batalkan Sesi",
            command=self._cancel_current_session,
            fg_color=BG_SURFACE,
            hover_color=ACCENT,
            border_width=1,
            border_color=BORDER,
            text_color=FG_MUTED,
            font=("Segoe UI", 12, "bold"),
            height=38,
            corner_radius=10,
            state="disabled",
        )
        self.cancel_session_button.pack(padx=10, pady=(0, 12), fill="x")

        # Pintasan ringkas dan tenang
        info = ctk.CTkFrame(
            sidebar_scroll,
            fg_color=BG_CARD,
            corner_radius=14,
            border_width=1,
            border_color=BORDER,
        )
        info.pack(padx=10, pady=(0, 8), fill="x")

        ctk.CTkLabel(
            info,
            text="PINTASAN KEYBOARD",
            font=("Segoe UI", 10, "bold"),
            text_color=FG_MUTED,
        ).pack(anchor="w", padx=14, pady=(12, 8))

        controls = [
            ("SPACE", "Mulai sesi foto"),
            ("F", "Ganti filter kamera"),
            ("M", "Sticker kamera ON/OFF"),
            ("S", "Ganti sticker"),
            ("ESC", "Batal / kembali"),
        ]
        for key, desc in controls:
            row = ctk.CTkFrame(info, fg_color="transparent")
            row.pack(fill="x", padx=14, pady=3)
            ctk.CTkLabel(
                row,
                text=key,
                font=("Consolas", 10, "bold"),
                text_color=CYAN,
                fg_color=BG_SURFACE,
                corner_radius=6,
                width=54,
                height=22,
            ).pack(side="left")
            ctk.CTkLabel(
                row,
                text=desc,
                font=("Segoe UI", 11),
                text_color=FG_SOFT,
                anchor="w",
            ).pack(side="left", padx=10)

        ctk.CTkLabel(info, text="", height=8).pack()

    def _set_edit_photo_enabled(self, enabled: bool):
        edit_btn = getattr(self, "edit_photo_button", None)
        if edit_btn is not None:
            try:
                if edit_btn.winfo_exists():
                    if enabled:
                        edit_btn.configure(
                            state="normal",
                            fg_color=BLUE,
                            hover_color=BLUE_HOVER,
                            border_color=CYAN,
                            text_color=FG_TEXT,
                        )
                    else:
                        edit_btn.configure(
                            state="disabled",
                            fg_color=BG_SURFACE,
                            hover_color=BG_SURFACE_HOVER,
                            border_color=BORDER,
                            text_color=FG_MUTED,
                        )
            except tk.TclError:
                pass

        together_page = getattr(self, "_together_page", None)
        if together_page is not None and not getattr(together_page, "_destroyed", True):
            together_page.set_edit_photo_enabled(enabled)

    def _enter_photo_edit_mode(self):
        preview = getattr(self, "_active_preview", None)
        if preview is None or getattr(preview, "_closed", True) or preview.is_editing:
            return

        together_page = getattr(self, "_together_page", None)
        if together_page is not None and not getattr(together_page, "_destroyed", True):
            together_page.hide_default_sidebar()
            preview.enter_edit_mode(sidebar_parent=together_page.sidebar_host)
        elif hasattr(self, "sidebar") and self.sidebar.winfo_exists():
            if hasattr(self, "sidebar_default_frame") and self.sidebar_default_frame.winfo_exists():
                self.sidebar_default_frame.pack_forget()
            preview.enter_edit_mode(sidebar_parent=self.sidebar)
        else:
            preview.enter_edit_mode(sidebar_parent=None)

        self._set_status_safe(
            "✏️ Mode Edit Foto — Klik 'Tambahkan Stiker' lalu atur posisinya di preview",
            "#60a5fa",
        )

    def _on_preview_edit_mode_change(self, is_editing: bool):
        if is_editing:
            return
        together_page = getattr(self, "_together_page", None)
        if together_page is not None and not getattr(together_page, "_destroyed", True):
            together_page.show_default_sidebar()
        elif hasattr(self, "sidebar_default_frame"):
            try:
                if self.sidebar_default_frame.winfo_exists():
                    self.sidebar_default_frame.pack(fill="both", expand=True)
            except tk.TclError:
                pass

    def _build_footer(self):
        footer_h = 36
        footer = tk.Canvas(
            self,
            bg=BG_MID,
            height=footer_h,
            highlightthickness=0,
            bd=0,
        )
        footer.grid(row=2, column=0, columnspan=2, sticky="ew")
        self._studio_footer_bg_tk = None
        self._studio_footer_icon_tk = ImageTk.PhotoImage(
            render_brand_camera_icon(20),
            master=footer,
        )
        self._studio_footer_after = None
        self._studio_footer_last_w = 0

        self.status_label = ctk.CTkLabel(
            footer,
            text="●  Siap",
            font=("Segoe UI", 10, "bold"),
            text_color=GREEN,
            fg_color=BG_CARD,
            corner_radius=8,
            padx=10,
            pady=2,
        )

        def _render_studio_footer():
            self._studio_footer_after = None
            try:
                if not footer.winfo_exists():
                    return
            except tk.TclError:
                return
            w = max(footer.winfo_width(), 1)
            if w < 120:
                w = 1200
            if abs(w - self._studio_footer_last_w) < 8 and self._studio_footer_bg_tk is not None:
                return
            self._studio_footer_last_w = w
            self._studio_footer_bg_tk = ImageTk.PhotoImage(
                render_wave_strip(w, footer_h, style="footer_studio"),
                master=footer,
            )
            footer.delete("all")
            footer.create_image(0, 0, anchor="nw", image=self._studio_footer_bg_tk)
            footer.create_image(26, footer_h // 2, image=self._studio_footer_icon_tk)
            footer.create_text(
                44,
                footer_h // 2,
                text="FotoSkuy Studio  •  Simpan otomatis  •  QR Landing Page",
                anchor="w",
                font=("Segoe UI", 10),
                fill=FG_MUTED,
            )
            footer.create_window(w - 18, footer_h // 2, window=self.status_label, anchor="e")

        def _on_footer_cfg(_event=None):
            if self._studio_footer_after is not None:
                try:
                    self.after_cancel(self._studio_footer_after)
                except tk.TclError:
                    pass
            self._studio_footer_after = self.after(60, _render_studio_footer)

        footer.bind("<Configure>", _on_footer_cfg)
        self.after(15, _render_studio_footer)

    # ── Template loading ─────────────────────────────────────────

    def _load_templates(self):
        templates = []

        project_dir = os.path.dirname(os.path.abspath(__file__))
        base_dir = os.path.join(project_dir, "assets", "templates")

        if not os.path.exists(base_dir):
            print(f"Folder template tidak ditemukan: {base_dir}")
            return []

        for folder_name in os.listdir(base_dir):
            folder_path = os.path.join(base_dir, folder_name)
            config_path = os.path.join(folder_path, "config.json")

            if not os.path.isdir(folder_path):
                continue

            if not os.path.exists(config_path):
                print(f"config.json tidak ditemukan: {folder_path}")
                continue

            try:
                with open(config_path, "r", encoding="utf-8") as config_file:
                    template_data = json.load(config_file)

                overlay_name = template_data.get(
                    "overlay_path",
                    "overlay.png"
                )

                template_data["overlay_full_path"] = os.path.join(
                    folder_path,
                    overlay_name
                )

                template_data["folder_path"] = folder_path
                template_data["thumbnail_path"] = os.path.join(
                    folder_path,
                    "thumbnail.png"
                )

                templates.append(template_data)

            except Exception as error:
                print(
                    f"Gagal membaca template '{folder_name}': {error}"
                )

        print(f"{len(templates)} template ditemukan.")
        return templates

    # ── Camera controls ──────────────────────────────────────────

    def _start_live_cam(self):
        self._preview_paused = False
        idx = self._cam_index()
        self.live_cam.start(cam_index=idx)

    def _set_live_filter(self, filter_idx):
        """Simpan filter yang dipakai saat sesi foto agar sesi berikutnya memakainya lagi."""
        self.live_cam.set_filter(filter_idx)

    def _pause_idle_camera(self):
        if self._closing or self._session_active:
            return
        self._preview_paused = True
        self.live_cam.stop()
        self.live_cam._camera_status = "Siap — gerakkan mouse untuk preview"
        self.live_cam.canvas.delete("all")
        self.live_cam._canvas_img_id = None
        self.live_cam.canvas.image = None

    def _resume_idle_camera(self):
        if self._preview_paused and not self._closing and not self._session_active:
            self._start_live_cam()

    def _cam_index(self):
        selected = self.camera_var.get()
        try:
            return int(selected.split(" ")[1])
        except Exception:
            return 0

    def _on_camera_change(self, _value=None):
        if not self._session_active:
            self.live_cam.start(cam_index=self._cam_index())

    # ── Template selection → engine ──────────────────────────────

    def _start_configured_session(self, event=None):
        """Mulai sesi hanya setelah pengguna selesai mengatur timer."""
        # Jika sedang di Play Together Room, Space memulai foto bersama (kecuali saat mengetik timer/nama).
        together_page = getattr(self, "_together_page", None)
        if together_page is not None and not getattr(together_page, "_destroyed", True):
            focused = self.focus_get()
            if event is not None and focused in (
                getattr(together_page, "timer_entry", None),
                getattr(self, "together_host_entry", None),
            ):
                return
            together_page.start_together_capture()
            return

        if self._selected_template is None or not hasattr(self, "timer_entry"):
            return
        try:
            if not self.timer_entry.winfo_exists():
                return
        except tk.TclError:
            return

        # Jangan mulai saat Space dipakai untuk mengetik di kolom timer atau nama.
        focused = self.focus_get()
        if event is not None and focused in (self.timer_entry, getattr(self, "owner_name_entry", None)):
            return

        self._normalize_timer_input()
        self.focus_set()
        self.on_template_select(self._selected_template)

    def on_template_select(self, template_data):
        if self._session_active or self._closing:
            return
        print(f"Template dipilih: {template_data.get('name')}")
        self._selected_template = template_data
        for card in getattr(self, "_template_cards", []):
            card.set_selected(card.template_data is template_data)

        # Disable tombol sementara
        self._session_active = True
        self._session_cancel.clear()
        self._set_ui_enabled(False)
        self.status_label.configure(text="🎬 Sesi foto sedang berjalan...", text_color=ORANGE)
        if not self.live_cam.stop():
            self._finish_session_ui()
            messagebox.showerror("Kamera Sibuk", "Kamera belum selesai merespons. Tunggu sebentar lalu coba lagi.")
            return
        
        
        self.live_cam.canvas.delete("all")
        self.live_cam._canvas_img_id = None
        self.live_cam.canvas.image = None
        self.live_cam.canvas.create_text(
            self.live_cam.PREVIEW_W // 2, self.live_cam.PREVIEW_H // 2,
            text="Sesi foto sedang berjalan", fill=FG_MUTED,
            font=("Segoe UI", 11, "bold"),
        )

        # Beri driver kamera Windows waktu singkat untuk melepas handle preview.
        # Tanpa jeda ini, CAP_DSHOW kadang terbuka tetapi mengirim frame hitam.
        session_args = (
            template_data,
            self._cam_index(),
            self.live_cam.current_filter,
            self._selected_timer_seconds(),
            self.challenge_pose_var.get(),
        )
        self.after(
            450,
            lambda: threading.Thread(
                target=self._run_session,
                args=session_args,
                daemon=True,
            ).start(),
        )

    def _validate_timer_keystroke(self, proposed_value):
        return proposed_value == "" or (proposed_value.isdigit() and len(proposed_value) <= 2)

    def _set_timer_seconds(self, seconds: int):
        clamped = max(2, min(10, int(seconds)))
        self.timer_var.set(str(clamped))
        self._sync_timer_pills()

    def _step_timer(self, delta: int):
        current = self._normalize_timer_input()
        self._set_timer_seconds(current + delta)

    def _sync_timer_pills(self):
        try:
            cur = int(self.timer_var.get().strip())
        except (TypeError, ValueError):
            cur = -1
        for sec, btn in getattr(self, "_timer_preset_buttons", {}).items():
            active = sec == cur
            try:
                if btn.winfo_exists():
                    if active:
                        btn.configure(
                            fg_color=ROYAL_BLUE_BRIGHT,
                            hover_color=BLUE_HOVER,
                            border_color=CYAN,
                            text_color=FG_TEXT,
                        )
                    else:
                        btn.configure(
                            fg_color=BG_INPUT,
                            hover_color=BG_SURFACE,
                            border_color=BORDER,
                            text_color=FG_SOFT,
                        )
            except tk.TclError:
                pass

    def _normalize_timer_input(self, event=None):
        try:
            seconds = int(self.timer_var.get().strip())
        except (TypeError, ValueError):
            seconds = 6
        seconds = max(2, min(10, seconds))
        self.timer_var.set(str(seconds))
        self._sync_timer_pills()
        if event is not None and getattr(event, "keysym", "") == "Return":
            self.focus_set()
        return seconds

    def _selected_timer_seconds(self):
        return self._normalize_timer_input()

    def _enqueue_session_frame(self, frame):
     if self._closing or frame is None:
         return
     with self._session_frame_lock:
         self._latest_session_frame = frame

    def _display_session_frame(self, frame):
        """Render frame sesi pada canvas utama. Dipanggil hanya dari thread UI."""
        if self._closing or frame is None or not hasattr(self, "live_cam"):
            return
        try:
            if not self.live_cam.winfo_exists():
                return
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            image = Image.fromarray(rgb)
            canvas_w = max(self.live_cam.canvas.winfo_width(), 2)
            canvas_h = max(self.live_cam.canvas.winfo_height(), 2)
            image.thumbnail((canvas_w, canvas_h), Image.BILINEAR)
            self.live_cam._update_canvas(image)
        except (tk.TclError, cv2.error):
            logging.exception("Frame sesi gagal ditampilkan")

    def _run_session(self, template_data, cam_index, filter_idx, timer_seconds, challenge_mode=False):
        try:
            engine = PhotoBoothEngine(
                template_data,
                camera_index=cam_index,
                cancel_event=self._session_cancel,
                timer_seconds=timer_seconds,
                challenge_mode=challenge_mode,
                frame_callback=self._enqueue_session_frame,
            )
            engine.filter_idx = filter_idx
            success = engine.capture()
            # Filter boleh diganti lewat tombol F, termasuk sebelum sesi dibatalkan.
            self._run_on_ui(self._set_live_filter, engine.filter_idx)
            if not success or self._session_cancel.is_set():
                self._finish_session()
                return

            # Selesai foto -> buka window preview mentah & pilihan scale 1x / 2x / 3x
            self._run_on_ui(self._open_upscale_window, engine)
        except Exception as e:
            logging.exception("Sesi foto gagal")
            self._run_on_ui(
                messagebox.showerror,
                "Sesi Foto Gagal",
                f"Sesi tidak dapat diselesaikan:\n{e}\n\nSil    akan coba lagi.",
            )
            self._finish_session()

    def _open_upscale_window(self, engine):
        if self._closing or self._session_cancel.is_set():
            self._finish_session_ui()
            return

        self._set_status_safe("✨ Pilih skala AI Upscale (1x / 2x / 3x)...", ORANGE)

        def handle_upscale_confirm(upscaled_photos, scale):
            self._upscale_window = None
            self._selected_scale = scale
            engine.output_scale = scale
            engine.photos = upscaled_photos
            # Perbarui koordinat crop agar sesuai dengan dimensi baru setelah upscale
            if getattr(engine, "is_together", False):
                engine.photo_boxes = [
                    (0, 0, img.shape[1], img.shape[0])
                    for img in upscaled_photos
                ]
                together_room = getattr(engine, "together_room", None)
                if together_room is not None:
                    together_room.notify_processing(
                        f"Host sedang menyusun template ({scale}x)..."
                    )
            else:
                engine.photo_boxes = [
                    get_group_guide_box(img.shape[1], img.shape[0])
                    for img in upscaled_photos
                ]

            self._set_status_safe(f"🎨 Memasukkan foto ({scale}x) ke template...", ORANGE)
            threading.Thread(
                target=self._process_after_upscale,
                args=(engine, scale),
                daemon=True,
            ).start()

        def handle_upscale_cancel():
            self._upscale_window = None
            self._set_status_safe("●  Sesi dibatalkan", FG_MUTED)
            together_page = getattr(engine, "together_page", None)
            if together_page is not None and not getattr(together_page, "_destroyed", True):
                together_page.reset_room_for_retake()
            self._finish_session_ui()

        self._upscale_window = UpscaleWindow(
            self,
            raw_photos_bgr=engine.photos,
            on_confirm=handle_upscale_confirm,
            on_cancel=handle_upscale_cancel,
        )

    def _init_shared_upload_state(self, engine):
        engine.shared_links = {"landing": None, "photo": None, "gif": None, "bundle": None}
        engine._upload_lock = threading.Lock()
        engine._kind_locks = {
            "photo": threading.Lock(),
            "gif": threading.Lock(),
            "bundle": threading.Lock(),
        }

    def _get_owner_name(self) -> str:
        var = getattr(self, "owner_name_var", None)
        return ((var.get() if var is not None else "") or "").strip() or "guest"

    def _ensure_session_meta(self, engine, reset: bool = False):
        if reset or not getattr(engine, "session_sid", None):
            engine.session_sid = new_sid()
            engine.session_now = datetime.now()
        mode = "together" if getattr(engine, "is_together", False) else "solo"
        together_room = getattr(engine, "together_room", None)
        host_name = getattr(together_room, "host_name", None) if mode == "together" else None
        engine.owner_name = (host_name or self._get_owner_name()).strip() or "guest"
        engine.session_mode = mode
        cfg = getattr(engine, "config", None) or {}
        engine.session_template = cfg.get("name", "template")

    def _upload_shared_asset(
        self,
        engine,
        kind: str,
        composite_path: str,
        gif_path: str | None,
        force_reupload: bool = False,
        ) -> str | None:
        if not hasattr(engine, "shared_links"):
            self._init_shared_upload_state(engine)
        self._ensure_session_meta(engine, reset=False)

        kind_lock = engine._kind_locks.get(kind) or engine._upload_lock
        with kind_lock:
            if not force_reupload:
                existing = engine.shared_links.get(kind)
                if existing:
                    return existing

            paths = build_paths(
                engine.owner_name,
                engine.session_mode,
                engine.session_template,
                now=engine.session_now,
                sid=engine.session_sid,
            )
            session_error = None
            try:
                final_ext = os.path.splitext(composite_path)[1] or ".jpg"
                final_remote = paths["file_path"]("final", final_ext)
                final_link = engine.upload_manager.upload_file(
                    composite_path, remote_path=final_remote, upsert=True
                )
                if not final_link:
                    raise RuntimeError(engine.upload_manager.last_error or "Gagal upload foto final.")
                engine.shared_links["photo"] = final_link

                gif_remote, gif_link = None, None
                if gif_path and os.path.isfile(gif_path):
                    gif_ext = os.path.splitext(gif_path)[1] or ".gif"
                    gif_remote = paths["file_path"]("gif", gif_ext)
                    gif_link = engine.upload_manager.upload_file(
                        gif_path, remote_path=gif_remote, upsert=True
                    )
                    if gif_link:
                        engine.shared_links["gif"] = gif_link

                raw_files = list(
                    getattr(engine, "raw_photo_paths", None)
                    or (engine.save_raw_photos(suffix="raw") if hasattr(engine, "save_raw_photos") else [])
                )
                uploaded_raws = []
                for idx, rpath in enumerate(raw_files, start=1):
                    if os.path.isfile(rpath):
                        rext = os.path.splitext(rpath)[1] or ".jpg"
                        rremote = paths["file_path"](f"raw-{idx}", rext)
                        if engine.upload_manager.upload_file(rpath, remote_path=rremote, upsert=True):
                            uploaded_raws.append(rremote)

                if kind == "bundle" and gif_path and os.path.isfile(gif_path):
                    bundle_local = engine.upload_manager.create_bundle(composite_path, gif_path)
                    bundle_remote = paths["file_path"]("bundle", "zip")
                    bundle_link = engine.upload_manager.upload_file(
                        bundle_local, remote_path=bundle_remote, upsert=True
                    )
                    if bundle_link:
                        engine.shared_links["bundle"] = bundle_link

                session_ok = engine.upload_manager.insert_photo_session(
                    session_id=paths["sid"],
                    owner_name=paths["owner_name"],
                    mode=paths["mode"],
                    template=paths["template_slug"],
                    final_path=final_remote,
                    gif_path=gif_remote,
                    raw_paths=uploaded_raws,
                )
                if session_ok and hasattr(engine.upload_manager, "build_landing_url"):
                    landing_url = engine.upload_manager.build_landing_url(paths["sid"])
                    if isinstance(landing_url, str) and landing_url.startswith(("http://", "https://")):
                        engine.shared_links["landing"] = landing_url
                elif not session_ok:
                    session_error = (
                        getattr(engine.upload_manager, "last_error", "").strip()
                        or "Gagal mendaftarkan sesi foto untuk Landing Page."
                    )
                link = engine.shared_links.get(kind) or final_link
            except Exception:
                logging.exception("Gagal mengupload %s ke Supabase", kind)
                link = None

            together_room = getattr(engine, "together_room", None)
            if link and together_room is not None:
                payload = {
                    k: engine.shared_links.get(k)
                    for k in ("landing", "photo", "gif", "bundle")
                    if engine.shared_links.get(k)
                }
                if hasattr(together_room, "set_shared_download_links"):
                    together_room.set_shared_download_links(payload, uploading=False, error=session_error)
                else:
                    for k, url in payload.items():
                        together_room.set_shared_download_link(k, url)
            elif not link and together_room is not None:
                detail = getattr(engine.upload_manager, "last_error", "").strip()
                together_room.set_shared_download_link(
                    kind,
                    None,
                    error=detail
                    or "Upload ke Supabase gagal. Periksa konfigurasi .env (SUPABASE_URL, SUPABASE_KEY, SUPABASE_BUCKET, LANDING_BASE_URL) dan koneksi internet.",
                )
            return link

    def _auto_upload_together_result(self, engine, composite_path: str, gif_path: str | None):
        """
        Auto-upload hasil Play Together ke Supabase Storage di background agar
        Host & Guest langsung mendapatkan link Landing Page yang sama seperti mode Solo.
        """
        together_room = getattr(engine, "together_room", None)
        if together_room is None:
            return

        # Satu panggilan sudah mengunggah foto final, GIF, foto raw, mendaftarkan sesi,
        # dan mengirim link Landing Page ke Guest tanpa upload berulang.
        self._upload_shared_asset(engine, "photo", composite_path, gif_path)

    def _process_after_upscale(self, engine, scale=1):
        try:
            if scale > 1:
                engine.save_raw_photos(suffix=f"upscale_{scale}x")
            result = engine.process()
            if not result:
                self._finish_session()
                return
            composite_path, gif_path = result
            self._init_shared_upload_state(engine)

            together_room = getattr(engine, "together_room", None)
            if together_room is not None:
                together_room.set_final_result(composite_path, gif_path, uploading=True)
                together_room.on_guest_upload_request = lambda kind: threading.Thread(
                    target=self._upload_shared_asset,
                    args=(engine, kind, composite_path, gif_path, False),
                    daemon=True,
                ).start()
                threading.Thread(
                    target=self._auto_upload_together_result,
                    args=(engine, composite_path, gif_path),
                    daemon=True,
                ).start()

            self._run_on_ui(self._show_preview, engine, composite_path, gif_path)
        except Exception as e:
            logging.exception("Gagal memproses template setelah upscale")
            self._run_on_ui(
                messagebox.showerror,
                "Proses Template Gagal",
                f"Gagal memasukkan foto ke template:\n{e}",
            )
            self._finish_session()

    def _show_preview(self, engine, composite_path, gif_path):
        is_together = bool(getattr(engine, "is_together", False))
        if not hasattr(engine, "shared_links"):
            self._init_shared_upload_state(engine)

        def do_upload(upload_path=None, include_gif=False, force_reupload=False):
            upload_path = upload_path or composite_path
            kind = "bundle" if include_gif else ("gif" if upload_path == gif_path else "photo")
            upload_type = "foto + GIF (ZIP)" if include_gif else ("GIF" if kind == "gif" else "foto")
            self._set_status_safe(f"📤 Menyiapkan link Supabase ({upload_type})...", ORANGE)

            def handle_upload_done(link):
                if link:
                    self._ensure_session_meta(engine, reset=False)
                    landing_url = engine.upload_manager.build_landing_url(engine.session_sid)
                    qr_path = engine.upload_manager.generate_qr(landing_url)
                    reupload = lambda: do_upload(upload_path, include_gif=include_gif, force_reupload=True)
                    return_to_result = lambda: self._show_preview(
                        engine, composite_path, gif_path
                    )
                    self._set_status_safe("✅ Link siap (sama untuk Host & Guest)!" if is_together else "✅ Upload selesai!", GREEN)
                    self._qr_window = engine.upload_manager.show_qr_window(
                        qr_path,
                        landing_url,
                        reupload_callback=reupload,
                        close_callback=return_to_result,
                        download_label="Foto + GIF — buka halaman untuk mengunduh" if include_gif else upload_type,
                        owner_name=engine.owner_name,
                        wait=False,
                        parent=self,
                    )
                else:
                    detail = getattr(engine.upload_manager, "last_error", "").strip()
                    if detail:
                        err_body = (
                            "Tidak bisa upload ke Supabase Storage.\n\n"
                            f"Penyebab:\n{detail}\n\n"
                            "Foto tetap tersimpan lokal dan kamu dapat mencoba upload lagi "
                            "dari halaman preview."
                        )
                    else:
                        err_body = (
                            "Tidak bisa upload ke Supabase Storage.\n"
                            "Pastikan laptop terhubung internet dan file .env berisi "
                            "SUPABASE_URL, SUPABASE_KEY, dan SUPABASE_BUCKET yang valid.\n\n"
                            "Foto tetap tersimpan lokal."
                        )
                    self._set_status_safe("❌ Upload ke Supabase gagal", ACCENT)
                    # Kembalikan halaman preview agar hasil foto & edit tidak hilang dan bisa dicoba ulang
                    self._show_preview(engine, composite_path, gif_path)
                    self.after(
                        0,
                        messagebox.showerror,
                        "Upload Supabase Gagal",
                        err_body,
                    )

            def _upload_worker():
                link = self._upload_shared_asset(
                    engine,
                    kind,
                    composite_path,
                    gif_path,
                    force_reupload=force_reupload,
                )
                self._run_on_ui(handle_upload_done, link)

            threading.Thread(target=_upload_worker, daemon=True).start()

        def do_retake():
            if is_together:
                self._session_active = False
                together_page = getattr(engine, "together_page", None)
                if together_page is not None and not getattr(together_page, "_destroyed", True):
                    together_page.reset_room_for_retake()
                return

            # Jalankan ulang sesi tanpa menutup app
            self._session_active = True
            self._session_cancel.clear()
            self._set_ui_enabled(False)
            if not self.live_cam.stop():
                self._finish_session_ui()
                messagebox.showerror("Kamera Sibuk", "Tunggu sebentar lalu pilih template lagi.")
                return
            self._set_status_safe("🔄 Retake...", ORANGE)
            retake_args = (
                engine.config,
                engine.camera_index,
                engine.filter_idx,
                engine.timer_seconds,
            )
            self.after(
                450,
                lambda: threading.Thread(
                    target=self._run_session,
                    args=retake_args,
                    daemon=True,
                ).start(),
            )

        def do_retake_one(photo_index):
            if is_together:
                together_page = getattr(engine, "together_page", None)
                if together_page is None or getattr(together_page, "_destroyed", True):
                    self._show_preview(engine, composite_path, gif_path)
                    return

                def on_single_retake_done(merged_bgr, motion_clip):
                    if merged_bgr is None:
                        self._run_on_ui(
                            self._show_retake_preview,
                            engine,
                            composite_path,
                            gif_path,
                            "Hasil sebelumnya tetap tersedia",
                        )
                        return
                    threading.Thread(
                        target=self._process_together_single_retake,
                        args=(engine, photo_index, merged_bgr, motion_clip, composite_path, gif_path),
                        daemon=True,
                    ).start()

                together_page.retake_single_take(photo_index, on_done=on_single_retake_done)
                return

            self._session_cancel.clear()
            self._session_active = True
            self._set_ui_enabled(False)
            if not self.live_cam.stop():
                messagebox.showerror("Kamera Sibuk", "Tunggu sebentar lalu coba ulang foto lagi.")
                self._run_on_ui(self._show_retake_preview, engine, composite_path, gif_path, "Kamera masih sibuk")
                return
            self._set_status_safe(f"🔄 Mengulang foto {photo_index + 1}...", ORANGE)
            self.after(
                450,
                lambda: threading.Thread(
                    target=self._run_single_retake,
                    args=(engine, photo_index, composite_path, gif_path),
                    daemon=True,
                ).start(),
            )

        def do_save():
            self._set_status_safe(f"💾 Tersimpan: {composite_path}", GREEN)
            self._finish_session()

        def do_print(photo_path, parent_window):
            def on_print_status(text, color):
                self._set_status_safe(text, color)

            def on_print_close():
                if getattr(preview, "_idle_timer", None) is not None:
                    preview._idle_timer.touch()

            PrintDialog(
                parent_window,
                photo_path,
                on_status=on_print_status,
                on_close=on_print_close,
            )

        def on_photo_edited(edited_path):
            # Hapus cache link foto, bundle & landing agar upload/QR memakai foto hasil edit terbaru
            engine.shared_links["landing"] = None
            engine.shared_links["photo"] = None
            engine.shared_links["bundle"] = None
            self._set_status_safe("✅ Hasil edit foto berhasil disimpan!", GREEN)
            together_room = getattr(engine, "together_room", None)
            if together_room is not None:
                together_room.set_final_result(edited_path, gif_path, uploading=True)
                threading.Thread(
                    target=self._auto_upload_together_result,
                    args=(engine, edited_path, gif_path),
                    daemon=True,
                ).start()

        def on_preview_close():
            if getattr(self, "_active_preview", None) is preview:
                self._active_preview = None
            self._set_edit_photo_enabled(False)
            self._on_preview_edit_mode_change(False)

        together_page = getattr(engine, "together_page", None)
        preview_parent = None
        preview_rowspan = 1
        if is_together and together_page is not None and not getattr(together_page, "_destroyed", True):
            together_page.on_edit_photo_click = self._enter_photo_edit_mode
            if hasattr(together_page, "stage_wrap") and together_page.stage_wrap.winfo_exists():
                preview_parent = together_page.stage_wrap
                preview_rowspan = 2
        elif hasattr(self, "capture_area"):
            try:
                if self.capture_area.winfo_exists():
                    preview_parent = self.capture_area
            except tk.TclError:
                preview_parent = None

        preview = PreviewWindow(
            composite_path,
            do_upload,
            do_retake,
            do_save,
            gif_path=gif_path,
            bundle_callback=lambda: do_upload(composite_path, include_gif=True),
            photo_previews=[engine.get_photo_preview(i) for i in range(len(engine.photos))],
            retake_one_callback=do_retake_one,
            print_callback=do_print,
            on_photo_edited=on_photo_edited,
            on_edit_mode_change=self._on_preview_edit_mode_change,
            on_close_callback=on_preview_close,
        )
        self._active_preview = preview
        preview.show(wait=False, parent=preview_parent, rowspan=preview_rowspan)
        self._set_edit_photo_enabled(True)

    def _process_together_single_retake(
        self,
        engine,
        photo_index: int,
        merged_bgr,
        motion_clip,
        old_composite_path: str,
        old_gif_path: str | None,
    ):
        try:
            scale = getattr(self, "_selected_scale", 1)
            engine.output_scale = scale
            photo_img = merged_bgr
            if scale > 1:
                upscaler = AIUpscaler()
                photo_img = upscaler.upscale_image(merged_bgr, scale)
            engine.photos[photo_index] = photo_img
            engine.photo_boxes[photo_index] = (0, 0, photo_img.shape[1], photo_img.shape[0])
            if motion_clip and photo_index < len(engine.motion_clips):
                engine.motion_clips[photo_index] = motion_clip
            if scale > 1:
                engine.save_raw_photos(suffix=f"upscale_{scale}x")

            result = engine.process()
            if not result:
                raise RuntimeError("Hasil foto ulang tidak dapat diproses.")
            new_composite, new_gif = result
            self._init_shared_upload_state(engine)

            together_room = getattr(engine, "together_room", None)
            if together_room is not None:
                together_room.set_final_result(new_composite, new_gif, uploading=True)
                together_room.on_guest_upload_request = lambda kind: threading.Thread(
                    target=self._upload_shared_asset,
                    args=(engine, kind, new_composite, new_gif, False),
                    daemon=True,
                ).start()
                threading.Thread(
                    target=self._auto_upload_together_result,
                    args=(engine, new_composite, new_gif),
                    daemon=True,
                ).start()

            self._run_on_ui(
                self._show_retake_preview,
                engine,
                new_composite,
                new_gif,
                f"✅ Foto {photo_index + 1} sudah diperbarui",
            )
        except Exception as exc:
            logging.exception("Memproses retake 1 foto Play Together gagal")
            self._run_on_ui(
                messagebox.showerror,
                "Retake Gagal",
                f"Foto sebelumnya tetap tersedia.\n{exc}",
            )
            self._run_on_ui(
                self._show_retake_preview,
                engine,
                old_composite_path,
                old_gif_path,
                "Hasil sebelumnya tetap tersedia",
            )

    def _run_single_retake(self, engine, photo_index, composite_path, gif_path):
        try:
            candidate = engine.retake_photo(photo_index)
            if candidate is not None and not self._session_cancel.is_set():
                scale = getattr(self, "_selected_scale", 1)
                candidate.output_scale = scale
                if scale > 1:
                    upscaler = AIUpscaler()
                    upscaled_img = upscaler.upscale_image(
                        candidate.photos[photo_index], scale
                    )
                    candidate.photos[photo_index] = upscaled_img
                    candidate.photo_boxes[photo_index] = get_group_guide_box(
                        upscaled_img.shape[1], upscaled_img.shape[0]
                    )
                    candidate.save_raw_photos(suffix=f"upscale_{scale}x")
                result = candidate.process()
                if not result:
                    raise RuntimeError("Hasil foto ulang tidak dapat diproses.")
                self._run_on_ui(
                    self._show_retake_preview,
                    candidate,
                    *result,
                    f"✅ Foto {photo_index + 1} sudah diperbarui",
                )
                return
        except Exception as e:
            logging.exception("Retake satu foto gagal")
            self._run_on_ui(
                messagebox.showerror,
                "Retake Gagal",
                f"Foto sebelumnya tetap tersedia.\n{e}",
            )
        self._run_on_ui(
            self._show_retake_preview,
            engine,
            composite_path,
            gif_path,
            "Hasil sebelumnya tetap tersedia",
        )

    def _show_retake_preview(self, engine, composite_path, gif_path, status):
        if self._closing:
            return
        self._set_status_safe(status, GREEN)
        self._show_preview(engine, composite_path, gif_path)

    def _finish_session(self):
        """Selesaikan sesi dari thread mana pun melalui antrean UI Tkinter."""
        if not self._closing:
            self._run_on_ui(self._finish_session_ui)

    def _finish_session_ui(self):
        if self._closing:
            return

        self._session_active = False
        self._preview_paused = False
        self._active_preview = None
        self._set_edit_photo_enabled(False)
        self._on_preview_edit_mode_change(False)

        if hasattr(self, "_idle_timer"):
            self._idle_timer.touch()

        self._set_ui_enabled(True)

        if hasattr(self, "live_cam"):
            try:
                if self.live_cam.winfo_exists():
                    self._start_live_cam()
            except tk.TclError:
                pass

        if hasattr(self, "status_label"):
            try:
                if self.status_label.winfo_exists() and self.status_label.cget("text_color") == ORANGE:
                    self.status_label.configure(
                        text="✅ Siap",
                        text_color=GREEN
                    )
            except tk.TclError:
                pass

    def _set_ui_enabled(self, enabled: bool):
        state = "normal" if enabled else "disabled"
        for attr, target_state in (
            ("camera_combo", "readonly" if enabled else "disabled"),
            ("timer_entry", state),
            ("timer_minus_btn", state),
            ("timer_plus_btn", state),
            ("owner_name_entry", state),
            ("start_session_button", "normal" if enabled else "disabled"),
            ("cancel_session_button", "disabled" if enabled else "normal"),
            ("back_button", "normal" if enabled else "disabled"),
        ):
            widget = getattr(self, attr, None)
            if widget is not None:
                try:
                    if widget.winfo_exists():
                        widget.configure(state=target_state)
                except tk.TclError:
                    pass
        # Visual hierarchy: Batalkan Sesi hanya menyala coral-pink ketika sesi aktif
        cancel_btn = getattr(self, "cancel_session_button", None)
        if cancel_btn is not None:
            try:
                if cancel_btn.winfo_exists():
                    if enabled:
                        cancel_btn.configure(fg_color=PINK_DISABLED_BG, text_color=PINK_DISABLED_TEXT)
                    else:
                        cancel_btn.configure(fg_color=ACCENT, text_color=FG_TEXT)
            except tk.TclError:
                pass
        for btn in getattr(self, "_timer_preset_buttons", {}).values():
            try:
                if btn.winfo_exists():
                    btn.configure(state=state)
            except tk.TclError:
                pass
        if hasattr(self, "scroll_frame"):
            try:
                if self.scroll_frame.winfo_exists():
                    for widget in self.scroll_frame.winfo_children():
                        if isinstance(widget, TemplateCard):
                            widget.btn.configure(state=state)
            except tk.TclError:
                pass

    def on_closing(self):
        if getattr(self, "_closing", False):
            return

        self._closing = True
        self._session_cancel.set()

        together_page = getattr(self, "_together_page", None)
        if together_page is not None:
            try:
                together_page.cleanup(blocking=True)
            except Exception:
                pass
            self._together_page = None

        if hasattr(self, "_idle_timer"):
            try:
                self._idle_timer.cancel()
            except Exception:
                pass

        if getattr(self, "_ui_after", None) is not None:
            try:
                self.after_cancel(self._ui_after)
            except Exception:
                pass

        if hasattr(self, "live_cam"):
            try:
                self.live_cam.stop()
            except Exception:
                pass

        self.destroy()

    def report_callback_exception(self, exc_type, exc_value, traceback):
        logging.error("Callback Tk gagal", exc_info=(exc_type, exc_value, traceback))


# ══════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    if sys.platform == "win32":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("FotoSkuy.PhotoBooth.App")
        except Exception:
            pass

    log_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "photobooth.log")
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        handlers=[
            RotatingFileHandler(log_path, maxBytes=1_000_000, backupCount=2, encoding="utf-8"),
            logging.StreamHandler(),
        ],
    )

    together_tpl_id = None
    owner_name_arg = ""
    if "--together-template" in sys.argv:
        idx = sys.argv.index("--together-template")
        if idx + 1 < len(sys.argv):
            together_tpl_id = sys.argv[idx + 1]
    if "--owner-name" in sys.argv:
        idx = sys.argv.index("--owner-name")
        if idx + 1 < len(sys.argv):
            owner_name_arg = sys.argv[idx + 1]

    use_legacy_tk = ("--tk" in sys.argv) or (together_tpl_id is not None)

    if not use_legacy_tk:
        try:
            from webview_app import run_desktop_app

            run_desktop_app(debug="--debug" in sys.argv)
            sys.exit(0)
        except Exception:
            logging.exception("PyWebView gagal dimulai, fallback ke CustomTkinter UI")

    app = App()
    app.protocol("WM_DELETE_WINDOW", app.on_closing)
    if together_tpl_id:
        app._app_mode = "together"
        if owner_name_arg:
            app.owner_name_var.set(owner_name_arg)
        matched = next(
            (
                tpl
                for tpl in app._load_templates()
                if os.path.basename(tpl.get("folder_path", "")) == together_tpl_id
            ),
            None,
        )
        if matched is not None:
            app._selected_template = matched
            app.after(60, lambda t=matched: app.show_together_room_page(t))
    app.mainloop()