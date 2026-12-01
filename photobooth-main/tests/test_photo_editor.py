import os
import sys
import tempfile
import tkinter as tk
import unittest
from unittest.mock import Mock, patch

import customtkinter as ctk
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import App
from preview_window import PreviewWindow
from sticker_editor import (
    PlacedSticker,
    StickerAsset,
    load_available_stickers,
    render_edited_photo,
)


class StickerRenderingTests(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmpdir.cleanup)

        # Foto dasar biru polos 400x600
        self.photo_path = os.path.join(self.tmpdir.name, "composite.jpg")
        Image.new("RGB", (400, 600), (20, 40, 200)).save(self.photo_path, "JPEG", quality=95)

        # Stiker kotak merah solid 100x100 RGBA
        self.sticker_path = os.path.join(self.tmpdir.name, "red_box.png")
        Image.new("RGBA", (100, 100), (255, 0, 0, 255)).save(self.sticker_path, "PNG")
        self.asset = StickerAsset(name="red_box", label="Red Box", path=self.sticker_path)

    def test_load_available_stickers_discovers_generated_pngs(self):
        stickers = load_available_stickers()
        self.assertGreaterEqual(len(stickers), 10)
        for stk in stickers:
            self.assertTrue(os.path.isfile(stk.path))
            with Image.open(stk.path) as im:
                self.assertEqual(im.mode, "RGBA")

    def test_render_edited_photo_composites_sticker_at_expected_position(self):
        with Image.open(self.sticker_path) as im:
            stk_img = im.convert("RGBA")

        placed = PlacedSticker(
            uid=1,
            asset=self.asset,
            pil_image=stk_img,
            cx=0.5,
            cy=0.5,
            scale=0.25,  # 100px wide on 400px photo
            angle=0.0,
        )
        out_path = os.path.join(self.tmpdir.name, "edited.jpg")
        render_edited_photo(self.photo_path, [placed], output_path=out_path)

        with Image.open(out_path) as result:
            self.assertEqual(result.size, (400, 600))
            # Tengah foto harus merah (stiker)
            r, g, b = result.getpixel((200, 300))
            self.assertGreater(r, 220)
            self.assertLess(g, 40)
            self.assertLess(b, 40)
            # Pojok kiri atas tetap biru (latar foto asli)
            r0, g0, b0 = result.getpixel((10, 10))
            self.assertLess(r0, 50)
            self.assertGreater(b0, 170)

    def test_render_edited_photo_clips_safely_near_edges_and_with_rotation(self):
        with Image.open(self.sticker_path) as im:
            stk_img = im.convert("RGBA")

        placed = PlacedSticker(
            uid=1,
            asset=self.asset,
            pil_image=stk_img,
            cx=0.02,
            cy=0.98,
            scale=0.4,
            angle=37.0,
        )
        render_edited_photo(self.photo_path, [placed], output_path=self.photo_path)
        with Image.open(self.photo_path) as result:
            self.assertEqual(result.size, (400, 600))
            # Area pojok kiri bawah terpengaruh warna merah stiker
            r, _, _ = result.getpixel((8, 592))
            self.assertGreater(r, 150)


class PreviewEditFlowUITests(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmpdir.cleanup)

        self.photo_path = os.path.join(self.tmpdir.name, "final.jpg")
        Image.new("RGB", (360, 540), (15, 30, 180)).save(self.photo_path, "JPEG", quality=95)

        self.sticker_path = os.path.join(self.tmpdir.name, "01_marker.png")
        Image.new("RGBA", (120, 120), (0, 240, 80, 255)).save(self.sticker_path, "PNG")

        self.root = ctk.CTk()
        self.root.withdraw()
        self.addCleanup(self._destroy_root)

        self.capture_area = tk.Frame(self.root)
        self.capture_area.grid(row=0, column=0, sticky="nsew")
        self.capture_area.grid_rowconfigure(0, weight=1)
        self.capture_area.grid_columnconfigure(0, weight=1)

        self.sidebar_host = ctk.CTkFrame(self.root, width=320)
        self.sidebar_host.grid(row=0, column=1, sticky="nsew")
        self.default_sidebar = ctk.CTkFrame(self.sidebar_host)
        self.default_sidebar.pack(fill="both", expand=True)

    def _destroy_root(self):
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    def test_edit_mode_hides_footer_replaces_sidebar_adds_sticker_and_saves_back(self):
        on_edited = Mock()
        edit_changes = []

        def on_edit_change(is_editing):
            edit_changes.append(is_editing)
            if not is_editing:
                self.default_sidebar.pack(fill="both", expand=True)

        preview = PreviewWindow(
            self.photo_path,
            upload_callback=Mock(),
            retake_callback=Mock(),
            save_callback=Mock(),
            photo_previews=[Image.new("RGB", (120, 90), (80, 80, 80))],
            retake_one_callback=Mock(),
            on_photo_edited=on_edited,
            on_edit_mode_change=on_edit_change,
        )
        preview.show(wait=False, parent=self.capture_area)
        self.root.update_idletasks()

        # Awalnya menu bawah (footer) tampil
        self.assertEqual(preview._footer.winfo_manager(), "pack")
        self.assertFalse(preview.is_editing)

        # Tekan tombol Edit Foto -> sembunyikan default sidebar & masuk mode edit
        self.default_sidebar.pack_forget()
        editor_sidebar = preview.enter_edit_mode(sidebar_parent=self.sidebar_host)
        self.root.update_idletasks()

        self.assertTrue(preview.is_editing)
        self.assertIsNotNone(editor_sidebar)
        # Menu bawah dihilangkan
        self.assertEqual(preview._footer.winfo_manager(), "")
        # Panel retake disembunyikan sementara
        self.assertEqual(preview._retake_panel.winfo_manager(), "")
        # Menu samping diganti dengan tombol "Tambahkan Stiker"
        self.assertFalse(editor_sidebar._gallery_open)
        # Opsi adjust ukuran & putar belum muncul sebelum stiker dipilih
        self.assertEqual(editor_sidebar.adjust_card.winfo_manager(), "")

        # Tekan menu "Tambahkan Stiker" -> galeri gambar stiker muncul
        editor_sidebar.add_sticker_btn.invoke()
        self.root.update_idletasks()
        self.assertTrue(editor_sidebar._gallery_open)
        self.assertIsNotNone(editor_sidebar.sticker_gallery)

        # Tambahkan stiker ke preview -> otomatis terpilih & opsi adjust ukuran/putar muncul
        custom_asset = StickerAsset(name="marker", label="Marker", path=self.sticker_path)
        placed = preview._editor_canvas.add_sticker(custom_asset)
        self.root.update_idletasks()
        self.assertIsNotNone(placed)
        self.assertEqual(editor_sidebar.adjust_card.winfo_manager(), "pack")

        # Deselect -> opsi adjust ukuran/putar hilang lagi, lalu pilih kembali -> muncul lagi
        preview._editor_canvas._select(None)
        self.root.update_idletasks()
        self.assertEqual(editor_sidebar.adjust_card.winfo_manager(), "")
        preview._editor_canvas._select(placed.uid)
        self.root.update_idletasks()
        self.assertEqual(editor_sidebar.adjust_card.winfo_manager(), "pack")

        placed.cx = 0.25
        placed.cy = 0.75
        preview._editor_canvas.set_selected_scale(0.35)
        preview._editor_canvas._redraw()
        self.root.update_idletasks()

        # Tekan Simpan -> simpan hasil edit & auto back ke halaman preview sebelumnya
        editor_sidebar.save_btn.invoke()
        self.root.update_idletasks()

        self.assertFalse(preview.is_editing)
        self.assertEqual(edit_changes, [True, False])
        on_edited.assert_called_once_with(self.photo_path)
        # Menu bawah & panel samping default kembali tampil
        self.assertEqual(preview._footer.winfo_manager(), "pack")
        self.assertEqual(self.default_sidebar.winfo_manager(), "pack")
        self.assertEqual(preview._retake_panel.winfo_manager(), "pack")

        # Verifikasi file foto asli sudah memuat stiker hijau pada posisi (25%, 75%)
        with Image.open(self.photo_path) as saved:
            r, g, b = saved.getpixel((int(360 * 0.25), int(540 * 0.75)))
            self.assertLess(r, 40)
            self.assertGreater(g, 200)

        preview._close()

    def test_cancel_edit_mode_preserves_original_photo_and_restores_ui(self):
        with open(self.photo_path, "rb") as f:
            original_bytes = f.read()

        on_edited = Mock()
        preview = PreviewWindow(
            self.photo_path,
            upload_callback=Mock(),
            retake_callback=Mock(),
            save_callback=Mock(),
            on_photo_edited=on_edited,
        )
        preview.show(wait=False, parent=self.capture_area)
        self.root.update_idletasks()

        editor_sidebar = preview.enter_edit_mode(sidebar_parent=self.sidebar_host)
        custom_asset = StickerAsset(name="marker", label="Marker", path=self.sticker_path)
        preview._editor_canvas.add_sticker(custom_asset)

        editor_sidebar.cancel_btn.invoke()
        self.root.update_idletasks()

        self.assertFalse(preview.is_editing)
        self.assertEqual(preview._footer.winfo_manager(), "pack")
        on_edited.assert_not_called()
        with open(self.photo_path, "rb") as f:
            self.assertEqual(f.read(), original_bytes)

        preview._close()

    def test_custom_user_image_works_like_sticker_with_position_size_rotation_and_save(self):
        # Gambar milik pengguna (JPG kuning polos)
        user_img_path = os.path.join(self.tmpdir.name, "my_logo.jpg")
        Image.new("RGB", (200, 120), (250, 220, 20)).save(user_img_path, "JPEG", quality=95)

        on_edited = Mock()
        preview = PreviewWindow(
            self.photo_path,
            upload_callback=Mock(),
            retake_callback=Mock(),
            save_callback=Mock(),
            on_photo_edited=on_edited,
        )
        preview.show(wait=False, parent=self.capture_area)
        self.root.update_idletasks()

        editor_sidebar = preview.enter_edit_mode(sidebar_parent=self.sidebar_host)
        self.root.update_idletasks()
        self.assertEqual(editor_sidebar.adjust_card.winfo_manager(), "")

        # Klik "Tambahkan Gambar Sendiri" dengan dialog file termock
        with patch("sticker_editor.filedialog.askopenfilename", return_value=user_img_path):
            editor_sidebar.add_custom_image_btn.invoke()
        self.root.update_idletasks()

        # Gambar pengguna masuk ke canvas, terpilih, dan opsi Ukuran & Putar tampil
        selected = preview._editor_canvas.get_selected()
        self.assertIsNotNone(selected)
        self.assertEqual(selected.asset.label, "My Logo")
        self.assertEqual(editor_sidebar.adjust_card.winfo_manager(), "pack")

        # Adjust posisi, ukuran, dan rotasi seperti stiker
        selected.cx = 0.75
        selected.cy = 0.25
        preview._editor_canvas.set_selected_scale(0.40)
        preview._editor_canvas.set_selected_angle(15.0)
        preview._editor_canvas._redraw()

        # Simpan & auto back
        editor_sidebar.save_btn.invoke()
        self.root.update_idletasks()

        self.assertFalse(preview.is_editing)
        on_edited.assert_called_once_with(self.photo_path)

        # Cek hasil akhir mengandung piksel kuning dari gambar pengguna pada posisi (75%, 25%)
        with Image.open(self.photo_path) as saved:
            r, g, b = saved.getpixel((int(360 * 0.75), int(540 * 0.25)))
            self.assertGreater(r, 200)
            self.assertGreater(g, 180)
            self.assertLess(b, 60)

        preview._close()


class AppSidebarEditIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmpdir.cleanup)

        self.photo_path = os.path.join(self.tmpdir.name, "session_final.jpg")
        Image.new("RGB", (320, 480), (10, 20, 120)).save(self.photo_path, "JPEG", quality=95)

        self.root = ctk.CTk()
        self.root.withdraw()
        self.addCleanup(self._destroy_root)

        self.root.grid_rowconfigure(1, weight=1)
        self.root.grid_columnconfigure(0, weight=1)
        self.root.grid_columnconfigure(1, weight=0, minsize=370)

        self.root.timer_var = ctk.StringVar(value="6")
        self.root.challenge_pose_var = ctk.BooleanVar(value=False)
        self.root._validate_timer_keystroke = App._validate_timer_keystroke.__get__(self.root)
        self.root._normalize_timer_input = App._normalize_timer_input.__get__(self.root)
        self.root._start_configured_session = Mock()
        self.root._cancel_current_session = Mock()
        self.root._set_status_safe = Mock()
        self.root._together_page = None
        self.root._active_preview = None
        self.root._set_edit_photo_enabled = App._set_edit_photo_enabled.__get__(self.root)
        self.root._enter_photo_edit_mode = App._enter_photo_edit_mode.__get__(self.root)
        self.root._on_preview_edit_mode_change = App._on_preview_edit_mode_change.__get__(self.root)

        self.root.capture_area = tk.Frame(self.root)
        self.root.capture_area.grid(row=1, column=0, sticky="nsew")
        self.root.capture_area.grid_rowconfigure(0, weight=1)
        self.root.capture_area.grid_columnconfigure(0, weight=1)

        App._build_sidebar(self.root)
        self.root.update_idletasks()

    def _destroy_root(self):
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    def test_preview_and_controls_edit_button_toggles_sticker_sidebar_and_saves(self):
        # Awalnya tombol Edit Hasil Foto di Preview & controls nonaktif
        self.assertEqual(self.root.edit_photo_button.cget("state"), "disabled")
        self.assertEqual(self.root.sidebar_default_frame.winfo_manager(), "pack")

        on_edited = Mock()
        preview = PreviewWindow(
            self.photo_path,
            upload_callback=Mock(),
            retake_callback=Mock(),
            save_callback=Mock(),
            on_photo_edited=on_edited,
            on_edit_mode_change=self.root._on_preview_edit_mode_change,
        )
        self.root._active_preview = preview
        preview.show(wait=False, parent=self.root.capture_area)
        self.root._set_edit_photo_enabled(True)
        self.root.update_idletasks()

        self.assertEqual(self.root.edit_photo_button.cget("state"), "normal")

        # Klik tombol Edit Hasil Foto di dalam menu Preview & controls
        self.root.edit_photo_button.invoke()
        self.root.update_idletasks()

        self.assertTrue(preview.is_editing)
        # Menu bawah dihilangkan
        self.assertEqual(preview._footer.winfo_manager(), "")
        # Menu samping Preview & controls diganti menu Tambahkan Stiker
        self.assertEqual(self.root.sidebar_default_frame.winfo_manager(), "")
        self.assertIsNotNone(preview._editor_sidebar)
        self.assertEqual(preview._editor_sidebar.winfo_manager(), "pack")

        # Klik Tambahkan Stiker -> galeri gambar muncul -> pilih stiker pertama -> Simpan
        preview._editor_sidebar.add_sticker_btn.invoke()
        self.root.update_idletasks()
        self.assertTrue(preview._editor_sidebar._gallery_open)

        stickers = load_available_stickers()
        preview._editor_canvas.add_sticker(stickers[0])
        preview._editor_sidebar.save_btn.invoke()
        self.root.update_idletasks()

        # Auto back ke halaman preview sebelumnya
        self.assertFalse(preview.is_editing)
        self.assertEqual(preview._footer.winfo_manager(), "pack")
        self.assertEqual(self.root.sidebar_default_frame.winfo_manager(), "pack")
        on_edited.assert_called_once_with(self.photo_path)

        preview._close()


if __name__ == "__main__":
    unittest.main()
