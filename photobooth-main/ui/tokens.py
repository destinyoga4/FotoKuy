"""FotoSkuy Design System Tokens — 'Playful Pop-Blue meets Pro Dark Studio'.

Sumber kebenaran tunggal untuk palet warna, tipografi, border radius, dan jarak
antar komponen di seluruh UI desktop FotoSkuy.
"""

from __future__ import annotations

import os
import tkinter as tk
import tkinter.font as tkfont
from PIL import ImageFont


# ── Welcome Screen Design Spec Tokens (1920x1080 reference) ───────
WELCOME_THEME = {
    "ref_width": 1920,
    "ref_height": 1080,
    # Typography (Baloo 2 -> Fredoka -> Nunito -> Arial Rounded MT Bold)
    "font_primary": "Baloo 2",
    "font_fallbacks": ("Baloo 2", "Fredoka", "Nunito", "Arial Rounded MT Bold", "Segoe UI"),
    "logo_size": 96,
    "logo_weight": 800,
    "logo_color": "#14206B",
    "headline_size": 56,
    "headline_weight": 800,
    "headline_color": "#14206B",
    "subtitle_size": 24,
    "subtitle_weight": 600,
    "subtitle_color": "#1E3A9E",
    "pill_text_size": 22,
    "pill_text_weight": 600,
    "pill_text_color": "#14206B",
    "pill_fill_rgba": (255, 255, 255, 102),      # white 40% opacity
    "pill_border_color": "#8FB4FF",
    "pill_border_width": 1.5,
    "pill_radius": 999,
    # Background & Organic Waves
    "bg_top_center": "#D6E6FF",
    "bg_mid": "#3F6BFF",
    "bg_edge": "#1B2F9E",
    "wave_mid": "#2A3FBF",
    "wave_deep": "#1B2A8A",
    "wave_light": "#6CA0FF",
    # Decorations
    "yellow": "#FFC72C",
    "sparkle_primary": "#2F6BFF",
    "sparkle_light": "#7CC4FF",
    "sparkle_min_size": 24,
    "sparkle_max_size": 40,
    "logo_camera_size": 110,
    "outline_camera_size": 180,
    "outline_camera_opacity": 0.40,
    "dashed_line_width": 2,
    # CTA Cards (2 cards centered, gap 48px)
    "card_width": 520,
    "card_height": 300,
    "card_gap": 48,
    "card_radius": 32,
    "card_padding": 32,
    "card_shadow_offset_y": 20,
    "card_shadow_blur": 20,                       # CSS blur 40px -> Gaussian radius ~20px
    "card_shadow_rgba": (20, 32, 107, 64),        # rgba(20, 32, 107, 0.25)
    "card_hover_shadow_offset_y": 28,
    "card_hover_shadow_blur": 26,
    "card_hover_shadow_rgba": (20, 32, 107, 92),
    "card_hover_lift_px": 6,
    "card_hover_duration_ms": 150,
    # Solo Card (Left)
    "solo_grad_top": "#5AA2FF",
    "solo_grad_bot": "#1F5CE0",
    "solo_label": "SOLO MODE",
    "solo_title": "Foto Sendiri",
    "solo_sub": "Ekspresi bebas • Template & filter",
    "solo_cta": "Mulai Solo →",
    # Group Card (Right)
    "group_grad_top": "#FF8FB5",
    "group_grad_bot": "#FF3D7F",
    "group_label": "GROUP • PLAY TOGETHER",
    "group_title": "Foto Bareng Teman",
    "group_sub": "Split-2 online • Undang via link",
    "group_cta": "Buat Room →",
    # Card Typography
    "card_label_size": 14,
    "card_label_spacing": 1,
    "card_title_size": 40,
    "card_sub_size": 16,
    "card_sub_alpha": 217,                        # white 85%
    "card_cta_size": 17,
}

_PIL_FONT_CACHE: dict[tuple[int, int], ImageFont.FreeTypeFont] = {}


def load_welcome_font(size_px: int, weight: int = 800) -> ImageFont.FreeTypeFont:
    """Muat font Baloo 2 TTF lokal sesuai weight (600/700/800), fallback ke Arial Rounded / Segoe UI."""
    sz = max(8, int(round(size_px)))
    w_key = 800 if weight >= 750 else (700 if weight >= 650 else 600)
    cache_key = (w_key, sz)
    cached = _PIL_FONT_CACHE.get(cache_key)
    if cached is not None:
        return cached

    project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    fonts_dir = os.path.join(project_root, "assets", "fonts")
    win_fonts = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")

    if w_key == 800:
        candidates = [
            os.path.join(fonts_dir, "Baloo2-ExtraBold.ttf"),
            os.path.join(fonts_dir, "Baloo2-Bold.ttf"),
            os.path.join(win_fonts, "ARLRDBD.TTF"),
            os.path.join(win_fonts, "segoeuib.ttf"),
            os.path.join(win_fonts, "arialbd.ttf"),
        ]
    elif w_key == 700:
        candidates = [
            os.path.join(fonts_dir, "Baloo2-Bold.ttf"),
            os.path.join(fonts_dir, "Baloo2-ExtraBold.ttf"),
            os.path.join(win_fonts, "ARLRDBD.TTF"),
            os.path.join(win_fonts, "segoeuib.ttf"),
        ]
    else:
        candidates = [
            os.path.join(fonts_dir, "Baloo2-SemiBold.ttf"),
            os.path.join(fonts_dir, "Baloo2-Bold.ttf"),
            os.path.join(win_fonts, "ARLRDBD.TTF"),
            os.path.join(win_fonts, "segoeui.ttf"),
        ]

    for path in candidates:
        if os.path.isfile(path):
            try:
                font = ImageFont.truetype(path, sz)
                _PIL_FONT_CACHE[cache_key] = font
                return font
            except Exception:
                continue

    fallback = ImageFont.load_default()
    _PIL_FONT_CACHE[cache_key] = fallback
    return fallback


# ── Palet Warna Utama ─────────────────────────────────────────────
# Pro Dark Studio (ruang kamera, sidebar, latar gelap)
BG_DARK = "#07102B"            # Deep Navy dasar studio
BG_MID = "#0B1B59"             # Deep Navy panel / header / sidebar
BG_CARD = "#0E2266"            # Kartu utama (glass surface di atas navy)
BG_SURFACE = "#142D80"         # Permukaan interaktif / tombol sekunder
BG_SURFACE_HOVER = "#1D40AD"   # Hover permukaan biru
BG_INPUT = "#091848"           # Kolom input (search, nama, timer)

# Royal Blue Wave Accents
ROYAL_BLUE = "#1D4ED8"
ROYAL_BLUE_BRIGHT = "#3B82F6"
BLUE = "#3B82F6"
BLUE_HOVER = "#60A5FA"
BLUE_LIGHT = "#7DD3FC"
CYAN = "#38BDF8"

# Glass Surface Borders (aproksimasi crisp untuk CustomTkinter + nilai RGBA untuk PIL)
BORDER = "#24479C"
BORDER_GLOW = "#53A8FF"
BORDER_DASHED = "#38BDF8"
GLASS_FILL_RGBA = (255, 255, 255, 16)
GLASS_BORDER_RGBA = (125, 211, 252, 62)

# Playful Accent (garis bawah, sparkle, indikator)
YELLOW = "#FACC15"
YELLOW_SOFT = "#FEF08A"
ORANGE = "#FACC15"

# CTA Primary Positive ("Mulai Sesi Foto", "Download", Status Siap)
GREEN = "#10B981"
GREEN_HOVER = "#34D399"
EMERALD = "#10B981"
EMERALD_HOVER = "#34D399"
EMERALD_TEXT = "#042318"

# CTA Secondary / Group / Cancel (Bubblegum Pink-Coral)
ACCENT = "#F43F5E"
ACCENT_HOVER = "#EC4899"
PINK = "#F43F5E"
PINK_HOVER = "#EC4899"
PINK_DISABLED_BG = "#3A1C3C"
PINK_DISABLED_TEXT = "#B5859B"

# Indigo aksen sekunder
INDIGO = "#4F46E5"
INDIGO_HOVER = "#6366F1"

# Tipografi / Kontras Teks
FG_TEXT = "#F8FAFC"            # Teks utama di latar gelap
FG_SOFT = "#CBD5E1"            # Teks sekunder kontras tinggi
FG_MUTED = "#94A3B8"           # Label keterangan halus
FG_DARK = "#042318"            # Teks gelap di atas tombol emerald/terang

# Khusus area tengah terang di Welcome/Home Screen
HOME_TEXT_DARK = "#0B174E"
HOME_SUB_DARK = "#1E3A8A"
HOME_PILL_BG = "#DBEAFE"
HOME_PILL_BORDER = "#93C5FD"


# ── Radius & Spacing Scale ────────────────────────────────────────
RADIUS_SM = 12
RADIUS_SUBCARD = 16
RADIUS_CARD = 20
RADIUS_HERO = 24
RADIUS_PILL = 999

SPACE_XS = 6
SPACE_SM = 10
SPACE_MD = 16
SPACE_LG = 24


# ── Tipografi Adaptif (Rounded Display + Clean Technical UI) ──────
_RESOLVED_FONTS: dict[str, str] = {}


def _resolve_font_family(candidates: tuple[str, ...], fallback: str = "Segoe UI") -> str:
    try:
        available = set(tkfont.families())
        for name in candidates:
            if name in available:
                return name
    except Exception:
        pass
    return fallback


def get_display_font() -> str:
    """Font bulat-modern yang ramah untuk judul brand & hero."""
    if "display" not in _RESOLVED_FONTS:
        _RESOLVED_FONTS["display"] = _resolve_font_family(
            ("Fredoka", "Plus Jakarta Sans", "Arial Rounded MT Bold", "Segoe UI Variable Display", "Segoe UI"),
            fallback="Segoe UI",
        )
    return _RESOLVED_FONTS["display"]


def get_heading_font() -> str:
    """Font tegas dan rapi untuk judul halaman & kartu."""
    if "heading" not in _RESOLVED_FONTS:
        _RESOLVED_FONTS["heading"] = _resolve_font_family(
            ("Plus Jakarta Sans", "Segoe UI Variable Display", "Segoe UI"),
            fallback="Segoe UI",
        )
    return _RESOLVED_FONTS["heading"]


def get_ui_font() -> str:
    """Font sans-serif bersih untuk kontrol studio, filter, & label teknis."""
    if "ui" not in _RESOLVED_FONTS:
        _RESOLVED_FONTS["ui"] = _resolve_font_family(
            ("Inter", "Plus Jakarta Sans", "Segoe UI"),
            fallback="Segoe UI",
        )
    return _RESOLVED_FONTS["ui"]


FONT_MONO = "Consolas"
