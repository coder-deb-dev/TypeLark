"""Retro-editorial palette, cross-platform fonts, QSS and paint helpers.

Everything visual in AutoTyper is painted with QPainter so the notch, sliders
and checkboxes are pixel-identical on Windows 11 and macOS Retina displays.
"""

from __future__ import annotations

from functools import lru_cache

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QIcon,
    QPainter,
    QPen,
    QPixmap,
)

# --------------------------------------------------------------------------- #
# Palette (sleek obsidian black theme)
# --------------------------------------------------------------------------- #

CREAM = "#0A0A0C"       # primary black notch surface
INK = "#F2F2F5"         # primary crisp light ink & active borders
BORDER = "#2A2A32"      # subtle metallic card & notch border
TERRACOTTA = "#E05A3F"  # warm editorial accent
MUTED = "#8E8E98"       # muted labels / secondary text
RULE = "#222229"        # thin horizontal dividers, scrollbar handle
TINT = "#2C1B18"        # active button tint, soft accent fills

# Closely related dark surfaces for inputs, code editor & banners.
PAPER = "#121216"       # input & code editor surface
PAPER_DEEP = "#1A1A21"  # editor gutter, pressed surface
ERROR_BG = "#2B1614"    # warning bar wash (error)
INFO_BG = "#161D26"     # warning bar wash (info / success)
PAPER_WHITE = "#15151B" # elevated dark control fill (checkboxes, segments, line highlight)

# --------------------------------------------------------------------------- #
# Typography
# --------------------------------------------------------------------------- #

MONO_FAMILIES = ["JetBrains Mono", "Menlo", "Consolas", "Courier New"]
SERIF_FAMILIES = ["Georgia", "Times New Roman", "Times"]

# Shared geometry (also used by the window painter).
PANEL_TOP = 10.0
PANEL_RADIUS = 16.0
SHADOW_DROP = 3.0
BORDER_WIDTH = 1.5
TAB_WIDTH = 54
TAB_HEIGHT = 21


def qcolor(value: str | QColor, alpha: int | None = None) -> QColor:
    c = QColor(value)
    if alpha is not None:
        c.setAlpha(max(0, min(255, int(alpha))))
    return c


def mix(a: str | QColor, b: str | QColor, t: float) -> QColor:
    """Blend two colours (t=0 -> a, t=1 -> b), preserving alpha."""
    ca, cb = QColor(a), QColor(b)
    t = max(0.0, min(1.0, float(t)))
    return QColor(
        round(ca.red() + (cb.red() - ca.red()) * t),
        round(ca.green() + (cb.green() - ca.green()) * t),
        round(ca.blue() + (cb.blue() - ca.blue()) * t),
        round(ca.alpha() + (cb.alpha() - ca.alpha()) * t),
    )


def mono_font(
    pixel_size: int = 10,
    *,
    bold: bool = True,
    spacing: float = 1.4,
    uppercase: bool = False,
) -> QFont:
    """Monospace technical label font (Menlo / Consolas / JetBrains Mono)."""
    font = QFont()
    font.setFamilies(MONO_FAMILIES)
    font.setPixelSize(max(6, int(pixel_size)))
    font.setWeight(QFont.Weight.Bold if bold else QFont.Weight.Normal)
    if spacing:
        font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, float(spacing))
    if uppercase:
        font.setCapitalization(QFont.Capitalization.AllUppercase)
    return font


def serif_font(
    pixel_size: int = 15,
    *,
    italic: bool = False,
    bold: bool = False,
    spacing: float = 0.0,
) -> QFont:
    """Editorial serif font (Georgia / Times New Roman)."""
    font = QFont()
    font.setFamilies(SERIF_FAMILIES)
    font.setPixelSize(max(6, int(pixel_size)))
    font.setItalic(bool(italic))
    font.setWeight(QFont.Weight.Bold if bold else QFont.Weight.Normal)
    if spacing:
        font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, float(spacing))
    return font


# --------------------------------------------------------------------------- #
# Application stylesheet (only for stock primitives such as tooltips/scrollbars)
# --------------------------------------------------------------------------- #

APP_QSS = f"""
QToolTip {{
    background-color: {PAPER_DEEP};
    color: {INK};
    border: 1px solid {BORDER};
    padding: 4px 7px;
    font-family: "Menlo", "Consolas", "Courier New";
    font-size: 11px;
}}
QScrollBar:vertical {{
    background: transparent;
    width: 8px;
    margin: 2px 0px 2px 2px;
}}
QScrollBar::handle:vertical {{
    background: {RULE};
    border-radius: 2px;
    min-height: 22px;
}}
QScrollBar::handle:vertical:hover {{ background: {MUTED}; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
    background: transparent;
}}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
QScrollBar:horizontal {{
    background: transparent;
    height: 8px;
    margin: 2px 2px 0px 2px;
}}
QScrollBar::handle:horizontal {{
    background: {RULE};
    border-radius: 2px;
    min-width: 22px;
}}
QScrollBar::handle:horizontal:hover {{ background: {MUTED}; }}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
    width: 0px;
    background: transparent;
}}
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{ background: transparent; }}
"""


# --------------------------------------------------------------------------- #
# Runtime-painted logo / window / tray icon
# --------------------------------------------------------------------------- #


def draw_logo(painter: QPainter, rect: QRectF, *, border: float | None = None) -> None:
    """Paint the terracotta tile with ink border and a cream serif 'A'."""
    size = min(rect.width(), rect.height())
    r = QRectF(
        rect.x() + (rect.width() - size) / 2.0,
        rect.y() + (rect.height() - size) / 2.0,
        size,
        size,
    )
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
    radius = size * 0.22
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(TERRACOTTA))
    painter.drawRoundedRect(r, radius, radius)

    pen_w = border if border is not None else max(1.0, size * 0.075)
    inset = pen_w / 2.0
    painter.setPen(
        QPen(
            QColor(BORDER),
            pen_w,
            Qt.PenStyle.SolidLine,
            Qt.PenCapStyle.RoundCap,
            Qt.PenJoinStyle.RoundJoin,
        )
    )
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawRoundedRect(
        r.adjusted(inset, inset, -inset, -inset),
        max(0.0, radius - inset),
        max(0.0, radius - inset),
    )

    font = QFont()
    font.setFamilies(SERIF_FAMILIES)
    font.setWeight(QFont.Weight.Bold)
    font.setPixelSize(max(6, int(round(size * 0.68))))
    painter.setFont(font)
    painter.setPen(QColor(INK))
    painter.drawText(
        r.adjusted(0.0, -size * 0.03, 0.0, -size * 0.03),
        int(Qt.AlignmentFlag.AlignCenter),
        "A",
    )
    painter.restore()


@lru_cache(maxsize=1)
def app_icon() -> QIcon:
    """Multi-resolution application / window icon loaded from NotchType.png."""
    from core.paths import resource_path

    icon = QIcon()
    png_path = resource_path("NotchType.png")
    source = QPixmap(str(png_path)) if png_path.exists() else QPixmap()
    if not source.isNull():
        for size in (16, 20, 24, 32, 48, 64, 128, 256):
            scaled = source.scaled(
                size,
                size,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            icon.addPixmap(scaled)
        return icon

    for size in (16, 20, 24, 32, 48, 64, 128, 256):
        pm = QPixmap(size, size)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        draw_logo(p, QRectF(0.5, 0.5, size - 1.0, size - 1.0), border=max(1.0, size * 0.07))
        p.end()
        icon.addPixmap(pm)
    return icon


@lru_cache(maxsize=1)
def tray_icon() -> QIcon:
    """Tray / menu-bar icon (same mark, crisp at small sizes)."""
    return app_icon()


def make_pixmap(size: int, painter_fn) -> QPixmap:
    """Utility for tests/tools: render *painter_fn(painter, rect)* to a pixmap."""
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    painter_fn(p, QRectF(0, 0, size, size))
    p.end()
    return pm
