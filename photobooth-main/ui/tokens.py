"""FotoSkuy Design System Tokens — 'Playful Pop-Blue meets Pro Dark Studio'.

Sumber kebenaran tunggal untuk palet warna, tipografi, border radius, dan jarak
antar komponen di seluruh UI desktop FotoSkuy.
"""

from __future__ import annotations

import tkinter as tk
import tkinter.font as tkfont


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
