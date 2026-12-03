import logging
import os
import tkinter as tk
from tkinter import messagebox

from PIL import Image, ImageTk, ImageSequence

from idle_timer import IdleTimer
from sticker_editor import StickerEditorCanvas, StickerEditorSidebar
<<<<<<< HEAD
from ui.theme import bind_smooth_scroll


BG = "#07102B"
SURFACE = "#0B1B59"
CARD = "#0E2266"
SURFACE_HOVER = "#1D40AD"
BORDER = "#24479C"
TEXT = "#F8FAFC"
MUTED = "#94A3B8"
ACCENT = "#F43F5E"
GREEN = "#10B981"
ORANGE = "#FACC15"
BLUE = "#60A5FA"
=======
from ui.theme import (
    ACCENT,
    BG_CARD as CARD,
    BG_DARK as BG,
    BG_MID as SURFACE,
    BG_SURFACE_HOVER as SURFACE_HOVER,
    BLUE,
    BLUE_HOVER,
    BLUE_LIGHT,
    BORDER,
    CYAN,
    FG_MUTED as MUTED,
    FG_TEXT as TEXT,
    GREEN,
    ORANGE,
    bind_smooth_scroll,
)
>>>>>>> 2ea9b28ebfcba275ca05cc99dd84fc8ae4f8ea00


class PreviewWindow:
    """Window preview hasil sesi dengan aksi upload, cetak, retake, dan simpan."""

    def __init__(
        self,
        composite_path: str,
        upload_callback,
        retake_callback,
        save_callback,
        gif_path: str = None,
        bundle_callback=None,
        photo_previews=None,
        retake_one_callback=None,
        print_callback=None,
        on_photo_edited=None,
        on_edit_mode_change=None,
        on_close_callback=None,
    ):
        self.composite_path = composite_path
        self.gif_path = gif_path
        self.upload_callback = upload_callback
        self.retake_callback = retake_callback
        self.save_callback = save_callback
        self.bundle_callback = bundle_callback
        self.photo_previews = photo_previews or []
        self.retake_one_callback = retake_one_callback
        self.print_callback = print_callback
        self.on_photo_edited = on_photo_edited
        self.on_edit_mode_change = on_edit_mode_change
        self.on_close_callback = on_close_callback
        self._retake_images = []
        self.result = None
        self.gif_frames = []
        self.frame_delay = 220
        self.frame_index = 0
        self._animation_after = None
        self._idle_timer = None
        self._closed = False
        self._close_notified = False
        self._focus_widgets = []
        self._is_editing = False
        self._editor_canvas = None
        self._editor_sidebar = None
        self._editor_sidebar_external = False
        self._gif_panel = None
        self._retake_panel = None
        self._footer = None
        self._folder_name = ""

    def show(self, wait=True, parent=None, rowspan=1):
        """Tampilkan hasil sebagai frame di aplikasi atau Toplevel untuk kompatibilitas."""
        self._embedded = parent is not None
        if self._embedded:
            self.root = tk.Frame(parent, bg=BG)
            self.root.grid(row=0, column=0, rowspan=rowspan, sticky="nsew")
            self.root.tkraise()
        else:
            self.root = tk.Toplevel()
            self.root.title("Preview Hasil Foto")
            self.root.configure(bg=BG)
            self.root.transient(self.root.master)
        self.root.bind("<Destroy>", self._on_destroy, add="+")
        self.root.bind("<Escape>", self._on_escape)

        screen_w = self.root.winfo_screenwidth()
        screen_h = self.root.winfo_screenheight()
        self._compact_layout = screen_w < 1180 or screen_h < 760
        margin = 32
        window_w = min(1120, max(600, screen_w - margin))
        window_h = min(820, max(500, screen_h - margin))
        if not self._embedded:
            self.root.geometry(f"{window_w}x{window_h}+{max(0, (screen_w-window_w)//2)}+{max(0, (screen_h-window_h)//2)}")
            self.root.minsize(min(600, screen_w - margin), min(500, screen_h - margin))
            self.root.maxsize(screen_w - margin, screen_h - margin)
            self.root.resizable(True, True)
            self.root.grab_set()

        # Perbesar foto, tetapi tetap sisakan ruang untuk header, tombol, dan panel retake.
        available_h = max(300, screen_h - 270)
        if self._compact_layout:
            self._preview_size = (
                max(280, min(390, (screen_w - 120) // 2)),
                max(300, min(available_h, 520)),
            )
        else:
            self._preview_size = (
                max(360, min(520, (screen_w - 360) // 2)),
                max(420, min(available_h, 640)),
            )

        outer = tk.Frame(self.root, bg=BG)
        outer.pack(fill="both", expand=True)
        # Garis aksen biru tipis di tepi atas layar hasil
        tk.Frame(outer, bg=BLUE, height=3).pack(fill="x", side="top")
        footer = tk.Frame(outer, bg=BG)
        footer.pack(fill="x", side="bottom")
        content = tk.Frame(outer, bg=BG)
        content.pack(fill="both", expand=True)
        self._outer = outer
        self._content = content
        self._footer = footer

        self.root.bind("<Tab>", self._focus_next, add="+")
        self.root.bind("<Shift-Tab>", self._focus_previous, add="+")

        header = tk.Frame(content, bg=BG)
        header.pack(fill="x", padx=24, pady=(14, 4))

        title_box = tk.Frame(header, bg=BG)
        title_box.pack(side="left", fill="x", expand=True)
        self._header_eyebrow = tk.Label(
            title_box, text="HASIL SESI PHOTOBOOTH", font=("Segoe UI", 9, "bold"),
            bg=BG, fg=CYAN,
        )
        self._header_eyebrow.pack(anchor="w")
        self._header_title = tk.Label(
            title_box, text="Hasil Foto Kamu", font=("Segoe UI", 21, "bold"),
            bg=BG, fg=TEXT,
        )
        self._header_title.pack(anchor="w")
        self._folder_name = os.path.basename(os.path.dirname(os.path.abspath(self.composite_path)))
        self._header_sub = tk.Label(
            title_box, text=f"✓  Tersimpan otomatis di folder {self._folder_name}",
            font=("Segoe UI", 10), bg=BG, fg=GREEN,
        )
        self._header_sub.pack(anchor="w", pady=(2, 0))

        # Pill status elegan di sisi kanan header
        status_pill = tk.Frame(header, bg=CARD, highlightthickness=1, highlightbackground=BORDER)
        status_pill.pack(side="right", anchor="n", pady=(6, 0))
        tk.Label(
            status_pill,
            text="●  SIAP DIUNDUH & DICETAK",
            font=("Segoe UI", 9, "bold"),
            bg=CARD,
            fg=CYAN,
            padx=12,
            pady=6,
        ).pack()

        try:
            self._load_previews()
        except Exception:
            self._close()
            raise

        preview_frame = tk.Frame(content, bg=BG)
        preview_frame.pack(fill="both", expand=True, padx=24, pady=(10, 4))
        preview_frame.pack_propagate(False)
        panel_side = "left"
        panel_pad = {"padx": (0, 14), "pady": (0, 8)}
        self._preview_frame = preview_frame
        self._panel_side = panel_side
        self._panel_pad = panel_pad

        photo_panel = tk.Frame(preview_frame, bg=CARD, highlightthickness=1, highlightbackground=BORDER)
        photo_panel.pack(side=panel_side, anchor="n", **panel_pad)
        self._photo_panel = photo_panel
        self._photo_panel_title = tk.Label(
            photo_panel, text="●  FINAL PHOTO", font=("Segoe UI", 10, "bold"),
            bg=CARD, fg=CYAN,
        )
        self._photo_panel_title.pack(anchor="w", padx=12, pady=(9, 6))
        tk.Frame(photo_panel, bg=BORDER, height=1).pack(fill="x", padx=10, pady=(0, 8))
        self._photo_label = tk.Label(photo_panel, bg=CARD, image=self.photo_tk)
        self._photo_label.pack(padx=10, pady=(0, 10))

        self._gif_panel = None
        if self.gif_frames:
            gif_panel = tk.Frame(preview_frame, bg=CARD, highlightthickness=1, highlightbackground=BORDER)
            gif_panel.pack(side=panel_side, anchor="n", **panel_pad)
            tk.Label(gif_panel, text="●  ANIMATED FRAME", font=("Segoe UI", 10, "bold"),
                     bg=CARD, fg=BLUE_LIGHT).pack(anchor="w", padx=12, pady=(9, 6))
            tk.Frame(gif_panel, bg=BORDER, height=1).pack(fill="x", padx=10, pady=(0, 8))
            self.gif_label = tk.Label(gif_panel, bg=CARD, image=self.gif_frames[0])
            self.gif_label.pack(padx=10, pady=(0, 10))
            self._gif_panel = gif_panel
            self._animation_after = self.root.after(self.frame_delay, self._animate_preview)

        self._retake_panel = None
        if self.photo_previews and self.retake_one_callback:
            self._retake_panel = self._build_retake_panel(preview_frame, panel_side)

        btn_frame = tk.Frame(footer, bg=BG)
        btn_frame.pack(fill="x", padx=24, pady=(8, 14))
        btn_style = {
            "font": ("Segoe UI", 10, "bold"), "relief": "flat", "cursor": "hand2",
            "padx": 12, "pady": 9, "bd": 0, "highlightthickness": 1,
            "highlightbackground": BORDER, "highlightcolor": BLUE_LIGHT,
        }

        actions = [
            ("Download & QR", BLUE, TEXT, BLUE_HOVER, TEXT, self._on_upload_photo),
        ]
        if self.print_callback:
            actions.append(("Print Foto", SURFACE, BLUE_LIGHT, SURFACE_HOVER, TEXT, self._on_print))
        actions.extend([
            ("Ulang Semua", SURFACE, ORANGE, SURFACE_HOVER, TEXT, self._on_retake),
            ("Selesai", SURFACE, MUTED, SURFACE_HOVER, TEXT, self._on_save),
        ])

        for column, (label, bg, fg, active_bg, active_fg, callback) in enumerate(actions):
            button = tk.Button(
                btn_frame,
                text=label,
                bg=bg,
                fg=fg,
                activebackground=active_bg,
                activeforeground=active_fg,
                command=callback,
                **btn_style,
            )
            button.grid(row=0, column=column, padx=4, sticky="ew")
            btn_frame.grid_columnconfigure(column, weight=1)
            self._focus_widgets.append(button)
            button.bind("<Return>", lambda _event, target=button: target.invoke())
            button.bind("<space>", lambda _event, target=button: target.invoke())

        self._idle_timer = IdleTimer(self.root, 120, self._on_idle_timeout)
        if self._focus_widgets:
            self._focus_widgets[0].focus_set()
        if wait and not self._embedded:
            self.root.wait_window()
        return self.result

    def _focus_next(self, _event=None):
        self._move_focus(1)
        return "break"

    def _focus_previous(self, _event=None):
        self._move_focus(-1)
        return "break"

    def _move_focus(self, direction):
        if not self._focus_widgets:
            return
        try:
            index = self._focus_widgets.index(self.root.focus_get())
        except ValueError:
            index = -1 if direction > 0 else 0
        self._focus_widgets[(index + direction) % len(self._focus_widgets)].focus_set()

    def _build_retake_panel(self, master, side="left"):
        panel = tk.Frame(master, bg=CARD, highlightthickness=1, highlightbackground=BORDER)
        panel.pack(side=side, padx=(8, 0) if side == "left" else 0,
                   pady=(0, 8) if side == "top" else 0, anchor="n")
        tk.Label(panel, text="RETAKE ONE", font=("Segoe UI", 10, "bold"),
                 bg=CARD, fg=ORANGE).pack(anchor="w", padx=12, pady=(9, 6))
        scroll = tk.Frame(panel, bg=CARD)
        scroll.pack(padx=7, pady=(0, 8))
        panel_width = 224
        height = min(360, max(140, 164 * len(self.photo_previews)))
        canvas = tk.Canvas(scroll, width=panel_width, height=height, bg=CARD, highlightthickness=0, bd=0)
        scrollbar = tk.Scrollbar(scroll, orient="vertical", command=canvas.yview,
                                 troughcolor=SURFACE, bg=BORDER, activebackground=ORANGE)
        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.pack(side="left")
        scrollbar.pack(side="right", fill="y")
        content = tk.Frame(canvas, bg=CARD)
        canvas.create_window((0, 0), window=content, anchor="nw", width=panel_width)
        content.bind("<Configure>", lambda _event: canvas.configure(scrollregion=canvas.bbox("all")))
        self._retake_thumb_size = (196, 126)
        for index, photo in enumerate(self.photo_previews):
            image = ImageTk.PhotoImage(self._make_retake_thumbnail(photo))
            self._retake_images.append(image)
            button = tk.Button(
                content, image=image, compound="top", text=f"↻ Ulang Foto {index + 1}",
                command=lambda idx=index: self._on_retake_one(idx),
                font=("Segoe UI", 10, "bold"), bg=SURFACE, fg=ORANGE,
                activebackground=SURFACE_HOVER, activeforeground=TEXT,
                relief="flat", cursor="hand2", padx=4, pady=4, highlightthickness=0,
            )
            button.pack(fill="x", padx=3, pady=3)
        bind_smooth_scroll(canvas, orientation="vertical", speed=1.0, container=panel)
        return panel

    def _make_retake_thumbnail(self, photo):
        """Thumbnail selagi proporsional supaya foto tetap terbaca saat diklik ulang."""
        max_w, max_h = self._retake_thumb_size
        thumb = photo.copy()
        thumb.thumbnail((max_w, max_h), Image.LANCZOS)
        return thumb

    def _reload_photo_preview(self):
        max_w, max_h = self._preview_size
        with Image.open(self.composite_path) as photo:
            photo.thumbnail((max_w, max_h), Image.LANCZOS)
            self.photo_tk = ImageTk.PhotoImage(photo)

    def _load_previews(self):
        max_w, max_h = self._preview_size
        self._reload_photo_preview()
        if self.gif_path and os.path.exists(self.gif_path):
            with Image.open(self.gif_path) as gif:
                self.frame_delay = max(80, gif.info.get("duration", 220))
                for frame in ImageSequence.Iterator(gif):
                    gif_frame = frame.convert("RGBA")
                    gif_frame.thumbnail((max_w, max_h), Image.LANCZOS)
                    self.gif_frames.append(ImageTk.PhotoImage(gif_frame))

    # ── Mode Edit Foto (Tambahkan Stiker) ─────────────────────────

    @property
    def is_editing(self) -> bool:
        return bool(self._is_editing)

    def _touch_idle(self):
        if self._idle_timer is not None:
            self._idle_timer.touch()

    def _on_escape(self, _event=None):
        if self._is_editing:
            self.cancel_edit_mode()
            return "break"
        self._on_save()
        return "break"

    def enter_edit_mode(self, sidebar_parent=None):
        """Masuk ke mode Edit Foto pada halaman yang sama:
        - Hilangkan pilihan menu di bawah (`self._footer`).
        - Ganti menu di samping dengan menu Tambahkan Stiker (`StickerEditorSidebar`).
        - Ubah area preview foto menjadi kanvas interaktif untuk atur posisi stiker.
        """
        if self._closed or self._is_editing:
            return None

        self._is_editing = True
        self._touch_idle()

        # 1. Hilangkan menu tombol di bawah
        if self._footer is not None:
            self._footer.pack_forget()

        # 2. Sembunyikan sementara panel GIF & Retake agar area edit foto lega dan fokus
        if self._gif_panel is not None:
            self._gif_panel.pack_forget()
        if self._retake_panel is not None:
            self._retake_panel.pack_forget()

        # 3. Perbarui judul halaman pada tampilan yang sama
        self._header_eyebrow.configure(text="EDIT MODE")
        self._header_title.configure(text="✏️  Edit hasil foto")
        self._header_sub.configure(
            text="Pilih stiker atau gambar sendiri di panel samping, lalu drag untuk atur posisinya",
            fg=BLUE,
        )
        self._photo_panel_title.configure(text="EDIT PHOTO  •  GESER STIKER / GAMBAR LANGSUNG DI PREVIEW")

        # 4. Ganti gambar statis di photo_panel dengan kanvas interaktif
        self._photo_label.pack_forget()

        # Hitung ukuran kanvas edit agar lega di dalam preview_frame
        try:
            self.root.update_idletasks()
            avail_w = self._preview_frame.winfo_width()
            avail_h = self._preview_frame.winfo_height()
        except tk.TclError:
            avail_w, avail_h = 0, 0

        if avail_w > 120 and avail_h > 120:
            side_reserve = 340 if sidebar_parent is None else 44
            edit_max_w = max(self._preview_size[0], avail_w - side_reserve)
            edit_max_h = max(self._preview_size[1], avail_h - 68)
        else:
            edit_max_w = max(self._preview_size[0], 480)
            edit_max_h = max(self._preview_size[1], 560)

        self._editor_canvas = StickerEditorCanvas(
            self._photo_panel,
            image_path=self.composite_path,
            max_size=(edit_max_w, edit_max_h),
            on_interaction=self._touch_idle,
            bg=CARD,
        )
        self._editor_canvas.pack(padx=10, pady=(0, 10))

        # Pusatkan photo_panel saat sidebar berada di panel kanan App
        if sidebar_parent is not None:
            self._photo_panel.pack_configure(side="top", anchor="center", padx=0, pady=(0, 8))

        # 5. Pasang menu samping "Tambahkan Stiker"
        sidebar_host = sidebar_parent if sidebar_parent is not None else self._preview_frame
        self._editor_sidebar_external = sidebar_parent is not None
        self._editor_sidebar = StickerEditorSidebar(
            sidebar_host,
            on_add_sticker=self._editor_canvas.add_sticker,
            on_scale_change=self._editor_canvas.set_selected_scale,
            on_angle_change=self._editor_canvas.set_selected_angle,
            on_delete_selected=self._editor_canvas.delete_selected,
            on_clear_all=self._editor_canvas.clear_all,
            on_save=self.save_edit_and_back,
            on_cancel=self.cancel_edit_mode,
            on_interaction=self._touch_idle,
        )
        self._editor_canvas.on_selection_change = self._editor_sidebar.sync_selected_sticker

        if self._editor_sidebar_external:
            self._editor_sidebar.pack(fill="both", expand=True)
        else:
            self._editor_sidebar.pack(side="right", fill="y", padx=(12, 0), pady=(0, 8))

        if self.on_edit_mode_change:
            self.on_edit_mode_change(True)

        return self._editor_sidebar

    def save_edit_and_back(self) -> bool:
        """Simpan hasil edit stiker ke file foto akhir lalu otomatis kembali ke halaman preview."""
        if self._closed or not self._is_editing or self._editor_canvas is None:
            return False

        try:
            self._editor_canvas.export_to_file(self.composite_path)
            self._reload_photo_preview()
            self._photo_label.configure(image=self.photo_tk)
        except Exception as exc:
            logging.exception("Gagal menyimpan hasil edit foto")
            messagebox.showerror(
                "Gagal Menyimpan Edit",
                f"Foto hasil edit tidak dapat disimpan:\n{exc}",
            )
            return False

        self._exit_edit_mode(saved=True)
        if self.on_photo_edited:
            self.on_photo_edited(self.composite_path)
        return True

    def cancel_edit_mode(self) -> bool:
        """Batalkan mode edit dan kembali ke halaman preview tanpa mengubah foto."""
        if self._closed or not self._is_editing:
            return False
        self._exit_edit_mode(saved=False)
        return True

    def _destroy_editor_widgets(self):
        if self._editor_canvas is not None:
            try:
                if self._editor_canvas.winfo_exists():
                    self._editor_canvas.destroy()
            except tk.TclError:
                pass
            self._editor_canvas = None

        if self._editor_sidebar is not None:
            try:
                if self._editor_sidebar.winfo_exists():
                    self._editor_sidebar.destroy()
            except tk.TclError:
                pass
            self._editor_sidebar = None
        self._editor_sidebar_external = False

    def _exit_edit_mode(self, saved: bool = False):
        self._is_editing = False
        self._destroy_editor_widgets()

        # Kembalikan tampilan photo_panel ke posisi & label semula
        self._photo_panel.pack_configure(side=self._panel_side, anchor="n", **self._panel_pad)
        self._photo_panel_title.configure(text="●  FINAL PHOTO")
        self._photo_label.pack(padx=10, pady=(0, 10))

        # Kembalikan panel GIF & Retake bila tersedia
        if self._gif_panel is not None:
            self._gif_panel.pack(side=self._panel_side, anchor="n", **self._panel_pad)
        if self._retake_panel is not None:
            self._retake_panel.pack(
                side=self._panel_side,
                padx=(8, 0) if self._panel_side == "left" else 0,
                pady=(0, 8) if self._panel_side == "top" else 0,
                anchor="n",
            )

        # Kembalikan header halaman preview
        self._header_eyebrow.configure(text="HASIL SESI PHOTOBOOTH")
        self._header_title.configure(text="Hasil Foto Kamu")
        if saved:
            self._header_sub.configure(
                text=f"✓  Hasil edit foto tersimpan di folder {self._folder_name}",
                fg=GREEN,
            )
        else:
            self._header_sub.configure(
                text=f"✓  Tersimpan otomatis di folder {self._folder_name}",
                fg=GREEN,
            )

        # Kembalikan pilihan menu di bawah (sebelum content agar selalu mendapat ruang)
        if self._footer is not None:
            self._footer.pack(fill="x", side="bottom", before=self._content)

        self._touch_idle()
        if self.on_edit_mode_change:
            self.on_edit_mode_change(False)

        if self._focus_widgets:
            try:
                self._focus_widgets[0].focus_set()
            except tk.TclError:
                pass

    def _animate_preview(self):
        self._animation_after = None
        if self._closed or not self.root.winfo_exists() or len(self.gif_frames) < 2:
            return
        self.frame_index = (self.frame_index + 1) % len(self.gif_frames)
        self.gif_label.configure(image=self.gif_frames[self.frame_index])
        self._animation_after = self.root.after(self.frame_delay, self._animate_preview)

    def _cancel_timers(self):
        if self._idle_timer is not None:
            self._idle_timer.cancel()
        if self._animation_after is not None:
            self.root.after_cancel(self._animation_after)
            self._animation_after = None

    def _notify_closed(self):
        if self._close_notified:
            return
        self._close_notified = True
        if self._is_editing:
            self._is_editing = False
            self._destroy_editor_widgets()
            if self.on_edit_mode_change:
                self.on_edit_mode_change(False)
        if self.on_close_callback:
            self.on_close_callback()

    def _on_destroy(self, event):
        if event.widget is self.root:
            if not self._closed:
                self._closed = True
                self._cancel_timers()
            self._notify_closed()

    def _close(self):
        if self._closed:
            return False
        self._closed = True
        self._cancel_timers()
        self._notify_closed()
        self.root.destroy()
        return True

    def _on_upload_photo(self):
        if self._closed:
            return
        self.result = "upload_photo"
        self._close()
        self.upload_callback(self.composite_path)

    def _on_upload_bundle(self):
        if self._closed:
            return
        self.result = "upload_bundle"
        self._close()
        self.bundle_callback()

    def _on_upload_gif(self):
        if self._closed:
            return
        self.result = "upload_gif"
        self._close()
        self.upload_callback(self.gif_path)

    def _on_retake(self):
        if self._closed:
            return
        self.result = "retake"
        self._close()
        self.retake_callback()

    def _on_retake_one(self, photo_index):
        if self._closed or not self.retake_one_callback or not 0 <= photo_index < len(self.photo_previews):
            return
        self.result = "retake_one"
        self._close()
        self.retake_one_callback(photo_index)

    def _on_idle_timeout(self):
        if self._closed:
            return
        if self._is_editing:
            self._touch_idle()
            return
        try:
            has_child_dialog = any(
                isinstance(child, tk.Toplevel) and child.winfo_exists()
                for child in self.root.winfo_children()
            )
        except tk.TclError:
            has_child_dialog = False
        if has_child_dialog:
            if self._idle_timer is not None:
                self._idle_timer.touch()
            return
        self._on_save()

    def _on_print(self):
        if self._closed or not self.print_callback:
            return
        if self._idle_timer is not None:
            self._idle_timer.touch()
        self.print_callback(self.composite_path, self.root)

    def _on_save(self):
        if self._closed:
            return
        self.result = "save"
        self._close()
        if self.save_callback:
            self.save_callback()
