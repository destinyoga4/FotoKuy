import os
import sys
import tempfile
import tkinter as tk
import unittest
from unittest.mock import Mock, patch

from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from preview_window import PreviewWindow
from print_manager import (
    CM_PER_INCH,
    DEFAULT_PRINT_BASE_CM,
    MAX_COPIES,
    MIN_COPIES,
    PrintDialog,
    PrintError,
    calculate_print_layout,
    compute_print_dpi,
    compute_target_print_inches,
    list_printers,
    print_image,
)


class PrintLayoutTests(unittest.TestCase):
    def test_long_strip_prints_exact_5x15cm_regardless_of_upscale(self):
        # A4 portrait @ 600 DPI = 4961x7016 px (21 x 29.7 cm)
        rot1, rect1 = calculate_print_layout((600, 1800), (4961, 7016), dpi=(600, 600))
        rot2, rect2 = calculate_print_layout((1200, 3600), (4961, 7016), dpi=(600, 600))
        self.assertFalse(rot1)
        self.assertFalse(rot2)
        self.assertEqual(rect1, rect2)

        w_cm = ((rect1[2] - rect1[0]) / 600.0) * CM_PER_INCH
        h_cm = ((rect1[3] - rect1[1]) / 600.0) * CM_PER_INCH
        self.assertAlmostEqual(w_cm, 5.0, places=1)
        self.assertAlmostEqual(h_cm, 15.0, places=1)

    def test_landscape_prints_horizontally_on_a4_and_rotates_on_narrow_4r(self):
        # Di kertas A4 (lebar 21 cm), landscape 1800x900 (~12.2x6.1 cm) muat horizontal tanpa diputar
        rot_a4, rect_a4 = calculate_print_layout((1800, 900), (4961, 7016), dpi=(600, 600))
        self.assertFalse(rot_a4)
        w_a4_cm = ((rect_a4[2] - rect_a4[0]) / 600.0) * CM_PER_INCH
        h_a4_cm = ((rect_a4[3] - rect_a4[1]) / 600.0) * CM_PER_INCH
        self.assertGreater(w_a4_cm, h_a4_cm)
        self.assertAlmostEqual(w_a4_cm * h_a4_cm, 75.0, delta=0.5)

        # Di kertas sempit 4R portrait (10.16 x 15.24 cm = 1200x1800 @ 300 DPI), auto-rotate 90° agar tidak mengecil
        rot_4r, rect_4r = calculate_print_layout((1800, 900), (1200, 1800), dpi=(300, 300))
        self.assertTrue(rot_4r)
        w_4r_cm = ((rect_4r[2] - rect_4r[0]) / 300.0) * CM_PER_INCH
        h_4r_cm = ((rect_4r[3] - rect_4r[1]) / 300.0) * CM_PER_INCH
        self.assertAlmostEqual(w_4r_cm * h_4r_cm, 75.0, delta=0.5)

    def test_wide_and_square_templates_enlarged_to_preserve_quality(self):
        # Portrait 2:3 (1200x1800) & Square (2160x2160) dibesarkan agar luas ~75 cm², tidak kekecilan 5x5 cm
        for size in ((1200, 1800), (2160, 2160)):
            w_in, h_in = compute_target_print_inches(size)
            w_cm, h_cm = w_in * CM_PER_INCH, h_in * CM_PER_INCH
            self.assertGreaterEqual(min(w_cm, h_cm), 7.0)
            self.assertAlmostEqual(w_cm * h_cm, 75.0, delta=0.5)

    def test_full_page_fit_when_target_box_is_none(self):
        rotate, rect = calculate_print_layout(
            (1800, 1200), (4961, 7016), dpi=(600, 600), target_box_inches=None
        )
        self.assertTrue(rotate)
        x0, y0, x1, y1 = rect
        self.assertEqual(y1 - y0, 7016)
        self.assertAlmostEqual((x1 - x0) / (y1 - y0), 1200 / 1800, places=3)

    def test_non_square_dpi_preserves_physical_aspect(self):
        rotate, rect = calculate_print_layout((1000, 1000), (600, 1200), dpi=(300, 600))
        self.assertFalse(rotate)
        x0, y0, x1, y1 = rect
        self.assertEqual((x0, y0, x1, y1), (0, 0, 600, 1200))

    def test_compute_print_dpi_matches_5x15cm_standard(self):
        self.assertEqual(DEFAULT_PRINT_BASE_CM, (5.0, 15.0))
        dpi_1x = compute_print_dpi((600, 1800))
        dpi_2x = compute_print_dpi((1200, 3600))
        self.assertAlmostEqual(dpi_1x[0], 305, delta=1)
        self.assertAlmostEqual(dpi_2x[0], 610, delta=1)

    def test_invalid_dimensions_raise(self):
        with self.assertRaises(ValueError):
            calculate_print_layout((0, 100), (1000, 1000))
        with self.assertRaises(ValueError):
            calculate_print_layout((100, 100), (0, 1000))


class PrintImageTests(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.img_path = os.path.join(self.tmpdir.name, "composite.jpg")
        Image.new("RGB", (800, 1200), (240, 98, 123)).save(self.img_path)

    def tearDown(self):
        self.tmpdir.cleanup()

    def test_missing_file_raises_print_error(self):
        with self.assertRaises(PrintError):
            print_image(os.path.join(self.tmpdir.name, "missing.jpg"), printer_name="Test")

    def test_invalid_copies_raises_print_error(self):
        with self.assertRaises(PrintError):
            print_image(self.img_path, printer_name="Test", copies=0)
        with self.assertRaises(PrintError):
            print_image(self.img_path, printer_name="Test", copies=MAX_COPIES + 1)

    @unittest.skipUnless(sys.platform == "win32", "Windows-only GDI print test")
    def test_windows_pdf_direct_print_multiple_copies(self):
        printers = list_printers()
        if "Microsoft Print to PDF" not in printers:
            self.skipTest("Microsoft Print to PDF tidak tersedia")

        out_pdf = os.path.join(self.tmpdir.name, "printed.pdf")
        result = print_image(
            self.img_path,
            printer_name="Microsoft Print to PDF",
            copies=2,
            output_path=out_pdf,
        )
        self.assertEqual(result["printer"], "Microsoft Print to PDF")
        self.assertEqual(result["copies"], 2)
        self.assertTrue(os.path.exists(out_pdf))
        self.assertGreater(os.path.getsize(out_pdf), 1000)


class PreviewPrintUiTests(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.img_path = os.path.join(self.tmpdir.name, "photo.jpg")
        Image.new("RGB", (600, 900), (40, 180, 140)).save(self.img_path)
        self.root = tk.Tk()
        self.root.withdraw()

    def tearDown(self):
        try:
            self.root.destroy()
        except tk.TclError:
            pass
        self.tmpdir.cleanup()

    def test_print_button_keeps_preview_open_and_opens_dialog(self):
        opened_dialogs = []

        def on_print(photo_path, parent_window):
            dialog = PrintDialog(parent_window, photo_path)
            opened_dialogs.append(dialog)

        preview = PreviewWindow(
            self.img_path,
            Mock(),
            Mock(),
            Mock(),
            print_callback=on_print,
        )

        with patch("print_manager.list_printers", return_value=["Printer A", "Printer B"]), \
             patch("print_manager.get_default_printer", return_value="Printer A"):
            preview.show(wait=False)
            self.root.update()

            print_buttons = [
                w for w in preview._focus_widgets
                if "Print Foto" in str(w.cget("text"))
            ]
            self.assertEqual(len(print_buttons), 1)

            # Klik tombol Print -> preview harus tetap terbuka
            print_buttons[0].invoke()
            self.root.update()

            self.assertFalse(preview._closed)
            self.assertTrue(preview.root.winfo_exists())
            self.assertEqual(len(opened_dialogs), 1)

            dialog = opened_dialogs[0]
            self.assertEqual(dialog.printer_var.get(), "Printer A")
            self.assertEqual(dialog.copies_var.get(), MIN_COPIES)

            # Uji stepper copies
            dialog._inc_copies()
            dialog._inc_copies()
            self.assertEqual(dialog.copies_var.get(), 3)
            dialog._dec_copies()
            self.assertEqual(dialog.copies_var.get(), 2)

            # Idle timeout tidak menutup PreviewWindow saat PrintDialog masih terbuka
            preview._on_idle_timeout()
            self.assertFalse(preview._closed)
            self.assertTrue(preview.root.winfo_exists())

            # Tutup PrintDialog -> PreviewWindow tetap terbuka
            dialog._handle_close()
            self.root.update()
            self.assertFalse(preview._closed)
            self.assertTrue(preview.root.winfo_exists())

            preview._close()


if __name__ == "__main__":
    unittest.main()
