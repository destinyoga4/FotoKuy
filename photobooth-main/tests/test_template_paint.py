import os
import sys
import time
import unittest
from types import SimpleNamespace

import customtkinter as ctk
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import App
from ui.templatePaint import (
    TemplatePaintPage,
    apply_crop_pil,
    constrain_end_point,
    draw_brush_stroke_pil,
    draw_shape_pil,
)
from ui.templateSetup import TemplateSetupPage
from ui.templateSlotEditor import TemplateSlotEditorPage


class PaintEngineTests(unittest.TestCase):
    def test_brush_stroke_single_point_and_polyline(self):
        img = Image.new("RGBA", (200, 200), (255, 255, 255, 255))
        draw_brush_stroke_pil(img, [(50, 50)], "#ff0000", 10)
        self.assertEqual(img.getpixel((50, 50))[:3], (255, 0, 0))
        self.assertEqual(img.getpixel((10, 10))[:3], (255, 255, 255))

        draw_brush_stroke_pil(img, [(20, 150), (180, 150)], "#0000ff", 8)
        self.assertEqual(img.getpixel((100, 150))[:3], (0, 0, 255))

    def test_shapes_outline_and_filled(self):
        img = Image.new("RGBA", (300, 300), (255, 255, 255, 255))

        draw_shape_pil(img, "rectangle", (20, 20), (80, 80), "#ff0000", 4, filled=True)
        self.assertEqual(img.getpixel((50, 50))[:3], (255, 0, 0))

        draw_shape_pil(img, "oval", (100, 20), (180, 100), "#00ff00", 4, filled=True)
        self.assertEqual(img.getpixel((140, 60))[:3], (0, 255, 0))

        draw_shape_pil(img, "triangle", (200, 20), (280, 100), "#0000ff", 4, filled=True)
        # Bagian tengah bawah segitiga pasti terisi, sudut kiri atas tetap putih
        self.assertEqual(img.getpixel((240, 80))[:3], (0, 0, 255))
        self.assertEqual(img.getpixel((202, 22))[:3], (255, 255, 255))

        draw_shape_pil(img, "diamond", (20, 140), (100, 220), "#ff00ff", 4, filled=True)
        self.assertEqual(img.getpixel((60, 180))[:3], (255, 0, 255))

        draw_shape_pil(img, "star", (120, 140), (220, 240), "#f97316", 4, filled=True)
        self.assertEqual(img.getpixel((170, 190))[:3], (249, 115, 22))

        draw_shape_pil(img, "line", (20, 270), (280, 270), "#111111", 6, filled=False)
        self.assertEqual(img.getpixel((150, 270))[:3], (17, 17, 17))

    def test_shift_constraint_and_crop_helper(self):
        end_sq = constrain_end_point((10, 10), (70, 30), "rectangle", shift_pressed=True)
        self.assertEqual(end_sq, (70.0, 70.0))

        end_line = constrain_end_point((0, 0), (100, 10), "line", shift_pressed=True)
        self.assertAlmostEqual(end_line[1], 0.0, places=4)

        img = Image.new("RGBA", (400, 600), (255, 255, 255, 255))
        cropped = apply_crop_pil(img, (50, 50, 250, 350))
        self.assertEqual(cropped.size, (200, 300))

        cropped_fit = apply_crop_pil(img, (50, 50, 250, 350), fit_size=(400, 600))
        self.assertEqual(cropped_fit.size, (400, 600))


class TemplatePaintWidgetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = ctk.CTk()
        cls.root.geometry("1100x760")
        cls.root.update_idletasks()

    @classmethod
    def tearDownClass(cls):
        try:
            cls.root.destroy()
        except Exception:
            pass

    def _make_page(self, width=600, height=900, on_continue=None):
        setup_data = {
            "name": "Test Paint Template",
            "width": width,
            "height": height,
            "resolution": f"{width}x{height}",
            "editor_mode": "paint",
        }
        page = TemplatePaintPage(
            self.root,
            setup_data=setup_data,
            on_continue=on_continue,
        )
        page.pack(fill="both", expand=True)
        self.root.update()
        page.refresh_full_display()
        self.root.update()
        return page

    def test_template_setup_emits_paint_and_upload_modes(self):
        received = []
        setup_page = TemplateSetupPage(
            self.root,
            on_continue=lambda data: received.append(data),
        )
        setup_page.template_name_var.set("Strip Lucu")
        setup_page.select_resolution("600x1800")

        setup_page.continue_to_editor("paint")
        setup_page.continue_to_editor("upload")
        setup_page.destroy()

        self.assertEqual(len(received), 2)
        self.assertEqual(received[0]["editor_mode"], "paint")
        self.assertEqual(received[0]["width"], 600)
        self.assertEqual(received[0]["height"], 1800)
        self.assertEqual(received[1]["editor_mode"], "upload")

    def test_paint_brush_undo_redo_and_export(self):
        exported = []
        page = self._make_page(600, 900, on_continue=lambda d: exported.append(d))
        self.addCleanup(page.destroy)

        page.select_tool("brush")
        page.select_color("#ef4444")
        page.brush_size = 16

        cx0, cy0 = page.image_to_canvas(100, 100)
        cx1, cy1 = page.image_to_canvas(300, 100)

        page.on_canvas_press(SimpleNamespace(x=cx0, y=cy0, state=0))
        page.on_canvas_drag(SimpleNamespace(x=cx1, y=cy1, state=0))
        page.on_canvas_release(SimpleNamespace(x=cx1, y=cy1, state=0))

        self.assertEqual(page.canvas_image.getpixel((200, 100))[:3], (239, 68, 68))

        page.undo()
        self.assertEqual(page.canvas_image.getpixel((200, 100))[:3], (255, 255, 255))

        page.redo()
        self.assertEqual(page.canvas_image.getpixel((200, 100))[:3], (239, 68, 68))

        page.continue_to_slot_editor()
        self.assertEqual(len(exported), 1)
        out_path = exported[0]["cropped_image_path"]
        self.addCleanup(lambda: os.path.exists(out_path) and os.remove(out_path))
        self.assertTrue(os.path.isfile(out_path))
        with Image.open(out_path) as saved:
            self.assertEqual(saved.size, (600, 900))
            self.assertEqual(saved.getpixel((200, 100))[:3], (239, 68, 68))

    def test_paint_shapes_and_crop_and_undo(self):
        page = self._make_page(600, 800)
        self.addCleanup(page.destroy)

        page.select_tool("triangle")
        page.select_color("#3b82f6")
        page.shape_filled = True

        sx, sy = page.image_to_canvas(100, 100)
        ex, ey = page.image_to_canvas(400, 400)
        page.on_canvas_press(SimpleNamespace(x=sx, y=sy, state=0))
        page.on_canvas_drag(SimpleNamespace(x=ex, y=ey, state=0))
        page.on_canvas_release(SimpleNamespace(x=ex, y=ey, state=0))

        self.assertEqual(page.canvas_image.getpixel((250, 350))[:3], (59, 130, 246))

        # Crop ke area 300x400
        page.select_tool("crop")
        csx, csy = page.image_to_canvas(50, 50)
        cex, cey = page.image_to_canvas(350, 450)
        page.on_canvas_press(SimpleNamespace(x=csx, y=csy, state=0))
        page.on_canvas_drag(SimpleNamespace(x=cex, y=cey, state=0))
        page.on_canvas_release(SimpleNamespace(x=cex, y=cey, state=0))

        self.assertIsNotNone(page._crop_rect)
        page.apply_crop(fit_to_initial=False)
        self.assertEqual(page.canvas_image.size, (300, 400))
        self.assertEqual((page.img_width, page.img_height), (300, 400))

        # Undo crop mengembalikan dimensi awal
        page.undo()
        self.assertEqual(page.canvas_image.size, (600, 800))

        # Crop & Fit mengembalikan ukuran awal 600x800
        page.select_tool("crop")
        csx, csy = page.image_to_canvas(50, 50)
        cex, cey = page.image_to_canvas(350, 450)
        page.on_canvas_press(SimpleNamespace(x=csx, y=csy, state=0))
        page.on_canvas_drag(SimpleNamespace(x=cex, y=cey, state=0))
        page.on_canvas_release(SimpleNamespace(x=cex, y=cey, state=0))
        page.apply_crop(fit_to_initial=True)
        self.assertEqual(page.canvas_image.size, (600, 800))

    def test_large_canvas_brush_drag_performance(self):
        page = self._make_page(1920, 1080)
        self.addCleanup(page.destroy)

        page.select_tool("brush")
        page.select_color("#34d3ad")

        start_x, start_y = page.image_to_canvas(100, 100)
        t0 = time.perf_counter()
        page.on_canvas_press(SimpleNamespace(x=start_x, y=start_y, state=0))
        for step in range(1, 120):
            nx, ny = page.image_to_canvas(100 + step * 12, 100 + (step % 25) * 8)
            page.on_canvas_drag(SimpleNamespace(x=nx, y=ny, state=0))
        page.on_canvas_release(SimpleNamespace(x=nx, y=ny, state=0))
        elapsed_ms = (time.perf_counter() - t0) * 1000.0

        # 120 event drag + commit resolusi 1920x1080 harus jauh di bawah 250ms
        self.assertLess(elapsed_ms, 250.0)

    def test_slot_editor_integration_and_back_preserves_drawing(self):
        exported = []
        page = self._make_page(600, 900, on_continue=lambda d: exported.append(d))
        page.select_tool("brush")
        page.select_color("#22c55e")
        page.brush_size = 20
        cx, cy = page.image_to_canvas(250, 250)
        page.on_canvas_press(SimpleNamespace(x=cx, y=cy, state=0))
        page.on_canvas_release(SimpleNamespace(x=cx, y=cy, state=0))
        page.continue_to_slot_editor()
        page.destroy()

        editor_data = exported[0]
        out_path = editor_data["cropped_image_path"]
        self.addCleanup(lambda: os.path.exists(out_path) and os.remove(out_path))

        went_back = []
        slot_page = TemplateSlotEditorPage(
            self.root,
            editor_data=editor_data,
            on_back=lambda d: went_back.append(d),
        )
        slot_page.go_back()
        slot_page.destroy()

        self.assertEqual(len(went_back), 1)
        self.assertEqual(went_back[0]["editor_mode"], "paint")

        reopened = TemplatePaintPage(self.root, setup_data=went_back[0])
        self.addCleanup(reopened.destroy)
        self.assertEqual(reopened.canvas_image.getpixel((250, 250))[:3], (34, 197, 94))


class AppTemplateNavigationTests(unittest.TestCase):
    def test_app_navigation_to_paint_slot_editor_and_upload_not_destroyed(self):
        app = App()
        self.addCleanup(lambda: app.winfo_exists() and app.destroy())
        app.update()

        app.show_template_setup_page()
        app.update()
        app.current_page.continue_to_editor("paint")
        app.update()
        self.assertIsInstance(app.current_page, TemplatePaintPage)
        self.assertTrue(app.current_page.winfo_exists())

        app.current_page.continue_to_slot_editor()
        app.update()
        out_path = app.current_page.background_path
        self.addCleanup(lambda: os.path.exists(out_path) and os.remove(out_path))
        self.assertIsInstance(app.current_page, TemplateSlotEditorPage)
        self.assertTrue(app.current_page.winfo_exists())

        app.current_page.go_back()
        app.update()
        self.assertIsInstance(app.current_page, TemplatePaintPage)
        self.assertTrue(app.current_page.winfo_exists())


if __name__ == "__main__":
    unittest.main()
