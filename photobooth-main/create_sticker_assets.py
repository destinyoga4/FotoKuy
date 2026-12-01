"""Generator aset stiker PNG transparan (RGBA) untuk fitur Edit Foto.

Menghasilkan stiker bergaya photobooth dengan tepi halus (anti-aliased)
dan outline putih die-cut di folder `assets/stickers/`.
"""

import math
import os
from PIL import Image, ImageDraw, ImageFilter, ImageFont


BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STICKERS_DIR = os.path.join(BASE_DIR, "assets", "stickers")


def _load_font(size: int):
    for name in ("segoeuib.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def _add_sticker_outline(img: Image.Image, border_px: int = 10) -> Image.Image:
    """Tambahkan outline putih khas die-cut sticker di sekeliling alpha."""
    alpha = img.split()[3]
    # Perluas alpha dengan MaxFilter berulang agar mulus
    expanded = alpha.copy()
    steps = max(1, border_px // 2)
    for _ in range(steps):
        expanded = expanded.filter(ImageFilter.MaxFilter(5))
    expanded = expanded.filter(ImageFilter.GaussianBlur(1.0))
    # Binarisasi lembut agar tepi putih tegas namun tetap anti-aliased
    lut = [min(255, int(v * 2.2)) for v in range(256)]
    expanded = expanded.point(lut)

    outline = Image.new("RGBA", img.size, (255, 255, 255, 0))
    outline.putalpha(expanded)
    return Image.alpha_composite(outline, img)


def _finalize(canvas: Image.Image, target_size=(256, 256), outline: bool = True) -> Image.Image:
    if outline:
        canvas = _add_sticker_outline(canvas, border_px=12)
    return canvas.resize(target_size, Image.LANCZOS)


def make_heart() -> Image.Image:
    s = 512
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    pts = []
    for deg in range(360):
        t = math.radians(deg)
        x = 16 * (math.sin(t) ** 3)
        y = -(13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t))
        pts.append((s / 2 + x * 11.2, s / 2 + y * 11.2 + 12))
    draw.polygon(pts, fill=(244, 63, 94, 255))
    # Inner softer pink highlight
    draw.ellipse([135, 130, 210, 195], fill=(255, 155, 178, 210))
    draw.ellipse([155, 145, 190, 175], fill=(255, 225, 232, 230))
    return _finalize(img)


def make_star() -> Image.Image:
    s = 512
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    cx, cy = s / 2, s / 2 + 10
    outer_r, inner_r = 195, 84
    pts = []
    for i in range(10):
        ang = math.radians(-90 + i * 36)
        r = outer_r if i % 2 == 0 else inner_r
        pts.append((cx + r * math.cos(ang), cy + r * math.sin(ang)))
    draw.polygon(pts, fill=(250, 204, 21, 255))
    # Inner glow
    inner_pts = []
    for i in range(10):
        ang = math.radians(-90 + i * 36)
        r = (outer_r * 0.65) if i % 2 == 0 else (inner_r * 0.65)
        inner_pts.append((cx + r * math.cos(ang), cy + r * math.sin(ang)))
    draw.polygon(inner_pts, fill=(254, 240, 138, 220))
    # Cute eyes & smile
    draw.ellipse([cx - 38, cy - 16, cx - 20, cy + 4], fill=(120, 53, 15, 255))
    draw.ellipse([cx + 20, cy - 16, cx + 38, cy + 4], fill=(120, 53, 15, 255))
    draw.arc([cx - 24, cy + 4, cx + 24, cy + 36], start=10, end=170, fill=(120, 53, 15, 255), width=7)
    return _finalize(img)


def make_crown() -> Image.Image:
    s = 512
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    pts = [
        (88, 365),
        (68, 175),
        (178, 255),
        (256, 120),
        (334, 255),
        (444, 175),
        (424, 365),
    ]
    draw.polygon(pts, fill=(245, 180, 30, 255))
    draw.rounded_rectangle([82, 345, 430, 398], radius=20, fill=(217, 140, 18, 255))
    # Crown top pearls
    for px, py in ((68, 165), (256, 112), (444, 165)):
        draw.ellipse([px - 22, py - 22, px + 22, py + 22], fill=(254, 240, 138, 255))
    # Gems
    draw.ellipse([236, 275, 276, 315], fill=(244, 63, 94, 255))
    draw.ellipse([146, 295, 180, 329], fill=(56, 189, 248, 255))
    draw.ellipse([332, 295, 366, 329], fill=(52, 211, 153, 255))
    return _finalize(img)


def make_sparkles() -> Image.Image:
    s = 512
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    def four_point(cx, cy, r_out, r_in, color):
        pts = []
        for i in range(8):
            ang = math.radians(i * 45)
            r = r_out if i % 2 == 0 else r_in
            pts.append((cx + r * math.cos(ang), cy + r * math.sin(ang)))
        draw.polygon(pts, fill=color)

    four_point(210, 235, 155, 42, (253, 224, 71, 255))
    four_point(210, 235, 95, 24, (255, 251, 214, 255))
    four_point(375, 145, 82, 22, (56, 189, 248, 255))
    four_point(358, 355, 70, 20, (244, 114, 182, 255))
    return _finalize(img)


def make_sunglasses() -> Image.Image:
    w, h = 640, 260
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    # Frame
    draw.rounded_rectangle([32, 52, 294, 216], radius=46, fill=(24, 24, 38, 255))
    draw.rounded_rectangle([346, 52, 608, 216], radius=46, fill=(24, 24, 38, 255))
    draw.rounded_rectangle([265, 80, 375, 118], radius=12, fill=(24, 24, 38, 255))
    # Gradient-feel lenses
    draw.rounded_rectangle([50, 70, 276, 198], radius=34, fill=(56, 189, 248, 235))
    draw.rounded_rectangle([364, 70, 590, 198], radius=34, fill=(168, 85, 247, 235))
    # Glare stripes
    draw.polygon([(80, 190), (145, 75), (185, 75), (120, 190)], fill=(255, 255, 255, 150))
    draw.polygon([(394, 190), (459, 75), (499, 75), (434, 190)], fill=(255, 255, 255, 150))
    return _finalize(img, target_size=(320, 130))


def make_ribbon() -> Image.Image:
    s = 512
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    pink = (244, 114, 182, 255)
    dark_pink = (219, 39, 119, 255)
    light_pink = (251, 207, 232, 255)
    # Tails
    draw.polygon([(225, 270), (135, 435), (195, 405), (225, 445), (255, 285)], fill=dark_pink)
    draw.polygon([(287, 270), (377, 435), (317, 405), (287, 445), (257, 285)], fill=dark_pink)
    # Left & Right loops
    draw.polygon([(256, 240), (75, 120), (55, 245), (90, 345), (256, 270)], fill=pink)
    draw.polygon([(256, 240), (437, 120), (457, 245), (422, 345), (256, 270)], fill=pink)
    draw.ellipse([105, 185, 210, 285], fill=light_pink)
    draw.ellipse([302, 185, 407, 285], fill=light_pink)
    # Center knot
    draw.rounded_rectangle([212, 205, 300, 298], radius=34, fill=dark_pink)
    draw.ellipse([232, 224, 266, 256], fill=light_pink)
    return _finalize(img)


def make_cat_ears() -> Image.Image:
    w, h = 640, 320
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    outer = (38, 38, 54, 255)
    inner = (249, 168, 212, 255)
    # Headband arc
    draw.arc([85, 150, 555, 430], start=190, end=350, fill=outer, width=26)
    # Left ear
    draw.polygon([(95, 260), (145, 45), (275, 200)], fill=outer)
    draw.polygon([(128, 232), (156, 98), (238, 198)], fill=inner)
    # Right ear
    draw.polygon([(545, 260), (495, 45), (365, 200)], fill=outer)
    draw.polygon([(512, 232), (484, 98), (402, 198)], fill=inner)
    return _finalize(img, target_size=(320, 160))


def make_flower() -> Image.Image:
    s = 512
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    cx, cy = s / 2, s / 2
    petal_colors = [
        (251, 113, 133, 255),
        (244, 114, 182, 255),
        (251, 146, 60, 255),
        (250, 204, 21, 255),
        (52, 211, 153, 255),
        (96, 165, 250, 255),
    ]
    for i in range(6):
        ang = math.radians(i * 60)
        px = cx + 115 * math.cos(ang)
        py = cy + 115 * math.sin(ang)
        r = 86
        draw.ellipse([px - r, py - r, px + r, py + r], fill=petal_colors[i])
    draw.ellipse([cx - 82, cy - 82, cx + 82, cy + 82], fill=(254, 240, 138, 255))
    # Cute face
    draw.ellipse([cx - 34, cy - 18, cx - 18, cy], fill=(120, 53, 15, 255))
    draw.ellipse([cx + 18, cy - 18, cx + 34, cy], fill=(120, 53, 15, 255))
    draw.arc([cx - 24, cy + 2, cx + 24, cy + 32], start=10, end=170, fill=(120, 53, 15, 255), width=7)
    return _finalize(img)


def make_butterfly() -> Image.Image:
    s = 512
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    # Upper wings
    draw.ellipse([54, 92, 256, 290], fill=(192, 132, 252, 255))
    draw.ellipse([256, 92, 458, 290], fill=(192, 132, 252, 255))
    draw.ellipse([94, 132, 224, 248], fill=(244, 114, 182, 255))
    draw.ellipse([288, 132, 418, 248], fill=(244, 114, 182, 255))
    # Lower wings
    draw.ellipse([96, 250, 252, 405], fill=(129, 140, 248, 255))
    draw.ellipse([260, 250, 416, 405], fill=(129, 140, 248, 255))
    draw.ellipse([136, 286, 212, 360], fill=(253, 224, 71, 255))
    draw.ellipse([300, 286, 376, 360], fill=(253, 224, 71, 255))
    # Body & antennae
    draw.rounded_rectangle([238, 150, 274, 375], radius=18, fill=(55, 48, 107, 255))
    draw.line([(248, 155), (212, 95)], fill=(55, 48, 107, 255), width=9)
    draw.line([(264, 155), (300, 95)], fill=(55, 48, 107, 255), width=9)
    draw.ellipse([200, 82, 224, 106], fill=(244, 114, 182, 255))
    draw.ellipse([288, 82, 312, 106], fill=(244, 114, 182, 255))
    return _finalize(img)


def make_party_hat() -> Image.Image:
    s = 512
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    # Cone
    draw.polygon([(256, 74), (104, 424), (408, 424)], fill=(59, 130, 246, 255))
    # Polka dots
    dots = [
        (256, 200, 22, (253, 224, 71, 255)),
        (200, 290, 24, (244, 114, 182, 255)),
        (312, 290, 24, (52, 211, 153, 255)),
        (162, 375, 22, (251, 146, 60, 255)),
        (256, 355, 24, (244, 114, 182, 255)),
        (350, 375, 22, (253, 224, 71, 255)),
    ]
    for dx, dy, r, col in dots:
        draw.ellipse([dx - r, dy - r, dx + r, dy + r], fill=col)
    # Bottom pom-pom trim
    for x in range(118, 400, 44):
        draw.ellipse([x - 24, 400, x + 24, 448], fill=(244, 63, 94, 255))
    # Top pom-pom
    draw.ellipse([214, 34, 298, 118], fill=(253, 224, 71, 255))
    return _finalize(img)


def make_lightning() -> Image.Image:
    s = 512
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    pts = [
        (296, 52),
        (124, 276),
        (246, 276),
        (206, 460),
        (392, 224),
        (268, 224),
    ]
    draw.polygon(pts, fill=(250, 204, 21, 255))
    inner = [
        (280, 96),
        (164, 254),
        (266, 254),
        (232, 405),
        (352, 244),
        (250, 244),
    ]
    draw.polygon(inner, fill=(254, 249, 195, 220))
    return _finalize(img)


def make_badge(text: str, bg_color, border_color) -> Image.Image:
    w, h = 560, 240
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle([32, 36, w - 32, h - 36], radius=64, fill=bg_color, outline=border_color, width=14)
    font = _load_font(86)
    bbox = draw.textbbox((0, 0), text, font=font)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    tx = (w - tw) / 2 - bbox[0]
    ty = (h - th) / 2 - bbox[1]
    draw.text((tx, ty), text, font=font, fill=(255, 255, 255, 255))
    return _finalize(img, target_size=(280, 120))


def make_rainbow() -> Image.Image:
    w, h = 560, 360
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    colors = [
        (244, 63, 94, 255),
        (251, 146, 60, 255),
        (250, 204, 21, 255),
        (52, 211, 153, 255),
        (96, 165, 250, 255),
        (192, 132, 252, 255),
    ]
    for i, col in enumerate(colors):
        pad = 44 + i * 24
        draw.arc([pad, pad, w - pad, (h - 20) * 2 - pad], start=180, end=360, fill=col, width=26)
    # Fluffy clouds
    for cx in (110, w - 110):
        draw.ellipse([cx - 64, 224, cx + 64, 316], fill=(248, 250, 252, 255))
        draw.ellipse([cx - 88, 248, cx - 8, 318], fill=(248, 250, 252, 255))
        draw.ellipse([cx + 8, 248, cx + 88, 318], fill=(248, 250, 252, 255))
    return _finalize(img, target_size=(280, 180))


def make_camera() -> Image.Image:
    s = 512
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    # Top viewfinder
    draw.rounded_rectangle([168, 108, 304, 178], radius=22, fill=(244, 114, 182, 255))
    draw.rounded_rectangle([346, 122, 412, 172], radius=14, fill=(250, 204, 21, 255))
    # Body
    draw.rounded_rectangle([64, 156, 448, 404], radius=48, fill=(56, 189, 248, 255))
    draw.rectangle([64, 246, 448, 314], fill=(14, 116, 144, 255))
    # Lens
    draw.ellipse([162, 190, 350, 378], fill=(248, 250, 252, 255))
    draw.ellipse([186, 214, 326, 354], fill=(30, 41, 59, 255))
    draw.ellipse([212, 240, 300, 328], fill=(59, 130, 246, 255))
    draw.ellipse([226, 250, 258, 282], fill=(255, 255, 255, 220))
    return _finalize(img)


def generate_all(output_dir: str = STICKERS_DIR) -> list[str]:
    os.makedirs(output_dir, exist_ok=True)
    builders = {
        "01_heart.png": make_heart,
        "02_star.png": make_star,
        "03_crown.png": make_crown,
        "04_sparkles.png": make_sparkles,
        "05_sunglasses.png": make_sunglasses,
        "06_ribbon.png": make_ribbon,
        "07_cat_ears.png": make_cat_ears,
        "08_flower.png": make_flower,
        "09_butterfly.png": make_butterfly,
        "10_party_hat.png": make_party_hat,
        "11_lightning.png": make_lightning,
        "12_rainbow.png": make_rainbow,
        "13_camera.png": make_camera,
        "14_cute.png": lambda: make_badge("CUTE!", (244, 63, 94, 255), (255, 205, 218, 255)),
        "15_bestie.png": lambda: make_badge("BESTIE", (20, 184, 166, 255), (153, 246, 228, 255)),
        "16_slay.png": lambda: make_badge("SLAY!", (139, 92, 246, 255), (221, 214, 254, 255)),
    }
    created = []
    for filename, fn in builders.items():
        path = os.path.join(output_dir, filename)
        img = fn()
        img.save(path, format="PNG")
        created.append(path)
    return created


if __name__ == "__main__":
    files = generate_all()
    print(f"Generated {len(files)} sticker assets in {STICKERS_DIR}")
