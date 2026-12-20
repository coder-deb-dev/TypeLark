"""Custom-painted controls shared by the notch, drawers and plugin manager.

Every visible control is drawn with ``QPainter`` so the retro-editorial look is
pixel-identical on Windows 11 and macOS Retina displays:

* :class:`IconButton`        gear / braces / minimize icons
* :class:`TypeButton`        the ``TYPE ►`` / countdown / ``STOP ■`` pill
* :class:`StatusPill`        ``UNLIMITED · ∞`` and live status badges
* :class:`DragTab`           raised top-centre tab with five dots
* :class:`RetroSlider`       QSlider with 1px track, terracotta fill, square thumb
* :class:`SquareCheck`       terracotta 14x14 checkbox with a crisp white check
* :class:`SegmentControl`    Human / Robot / Turbo Fast selector
* :class:`TextLink`, :class:`OutlineButton`, :class:`Rule`
* :class:`ElidedLabel`, :class:`WarningBar`
* :class:`NotchInput`        borderless auto-growing serif text input
* :class:`PythonCodeEdit`    inline Python editor with line numbers + highlighting
"""

from __future__ import annotations

import math
from typing import Callable, Iterable

from PySide6.QtCore import (
    QEvent,
    QPoint,
    QPointF,
    QRect,
    QRectF,
    QRegularExpression,
    QSize,
    Qt,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QFontMetricsF,
    QKeyEvent,
    QKeySequence,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPalette,
    QPen,
    QPolygonF,
    QSyntaxHighlighter,
    QTextCharFormat,
    QTextCursor,
    QTextFormat,
    QWheelEvent,
)
from PySide6.QtWidgets import (
    QAbstractButton,
    QLabel,
    QPlainTextEdit,
    QSizePolicy,
    QSlider,
    QWidget,
)

from .theme import (
    BORDER,
    CREAM,
    ERROR_BG,
    INFO_BG,
    INK,
    MUTED,
    PANEL_TOP,
    PAPER,
    PAPER_DEEP,
    PAPER_WHITE,
    RULE,
    TAB_HEIGHT,
    TAB_WIDTH,
    TERRACOTTA,
    TINT,
    mix,
    mono_font,
    qcolor,
    serif_font,
)

# --------------------------------------------------------------------------- #
# Shared micro helpers
# --------------------------------------------------------------------------- #

TRACK_GRAY = "#34343F"
STRING_GREEN = "#8AC97A"
NUMBER_RUST = "#F0A45D"
COMMENT_MUTED = "#6E6E7A"


def _aa(painter: QPainter) -> None:
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)


def _rrect(x: float, y: float, w: float, h: float, radius: float) -> QRectF:
    return QRectF(x, y, w, h)


# --------------------------------------------------------------------------- #
# Icon buttons (gear, braces, minimize)
# --------------------------------------------------------------------------- #


class IconButton(QAbstractButton):
    """Small square icon button painted in the editorial ink style."""

    KINDS = ("gear", "braces", "minimize", "plus", "close")

    def __init__(
        self,
        kind: str,
        width: int = 28,
        height: int = 28,
        *,
        parent: QWidget | None = None,
        tooltip: str = "",
        active_radius: float = 6.0,
        click_radius: float = 7.0,
    ) -> None:
        super().__init__(parent)
        if kind not in self.KINDS:
            raise ValueError(f"Unknown icon kind: {kind!r}")
        self.kind = kind
        self._hover = False
        self._active = False
        self._active_radius = active_radius
        self._click_radius = click_radius
        self.setFixedSize(width, height)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        if tooltip:
            self.setToolTip(tooltip)
        self.setAccessibleName(tooltip or kind)

    # -- state ----------------------------------------------------------------
    def is_active(self) -> bool:
        return self._active

    def set_active(self, active: bool) -> None:
        active = bool(active)
        if self._active != active:
            self._active = active
            self.update()

    def enterEvent(self, event) -> None:  # noqa: N802 - Qt naming
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover = False
        self.update()
        super().leaveEvent(event)

    # -- painting -------------------------------------------------------------
    def paintEvent(self, event) -> None:  # noqa: N802
        del event
        p = QPainter(self)
        _aa(p)
        w, h = float(self.width()), float(self.height())
        cx, cy = w / 2.0, h / 2.0

        # Background.
        bg: QColor | None = None
        border = 0.0
        if self._active and self.kind in ("gear", "braces"):
            bg = QColor(TINT)
            border = 1.0
            radius = self._active_radius
        elif self.isDown():
            bg = mix(TINT, INK, 0.18)
            radius = self._click_radius
        elif self._hover:
            bg = mix(CREAM, TINT, 0.6)
            radius = self._click_radius
        else:
            radius = self._active_radius

        if bg is not None:
            rect = QRectF(0.75, 0.75, w - 1.5, h - 1.5) if border else QRectF(0.5, 0.5, w - 1.0, h - 1.0)
            if border:
                p.setPen(QPen(QColor(INK), border))
            else:
                p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(bg)
            p.drawRoundedRect(rect, radius, radius)

        ink = QColor(INK)
        if self.isDown():
            ink = QColor(INK)

        if self.kind == "gear":
            self._paint_gear(p, cx, cy, ink)
        elif self.kind == "braces":
            self._paint_braces(p, cx, cy, ink)
        elif self.kind == "minimize":
            self._paint_minimize(p, cx, cy, ink)
        elif self.kind == "plus":
            self._paint_plus(p, cx, cy, ink)
        elif self.kind == "close":
            self._paint_close(p, cx, cy, ink)
        p.end()

    @staticmethod
    def _paint_gear(p: QPainter, cx: float, cy: float, ink: QColor) -> None:
        p.save()
        p.setPen(Qt.PenStyle.NoPen)
        # Eight rounded teeth radiating from the ring.
        for i in range(8):
            angle = math.radians(i * 45.0)
            ca, sa = math.cos(angle), math.sin(angle)
            p.setPen(QPen(ink, 2.1, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawLine(
                QPointF(cx + ca * 4.7, cy + sa * 4.7),
                QPointF(cx + ca * 6.9, cy + sa * 6.9),
            )
        p.setPen(QPen(ink, 2.0))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(QPointF(cx, cy), 4.3, 4.3)
        p.setPen(QPen(ink, 1.2))
        p.drawEllipse(QPointF(cx, cy), 1.35, 1.35)
        p.restore()

    @staticmethod
    def _paint_braces(p: QPainter, cx: float, cy: float, ink: QColor) -> None:
        font = mono_font(12, bold=True, spacing=0.0)
        p.setFont(font)
        p.setPen(ink)
        rect = QRectF(cx - 16, cy - 11, 32, 22)
        p.drawText(rect.translated(0, 0.5), int(Qt.AlignmentFlag.AlignCenter), "{ }")

    @staticmethod
    def _paint_minimize(p: QPainter, cx: float, cy: float, ink: QColor) -> None:
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(ink)
        p.drawRoundedRect(QRectF(cx - 6.5, cy - 1.05, 13.0, 2.1), 1.05, 1.05)

    @staticmethod
    def _paint_plus(p: QPainter, cx: float, cy: float, ink: QColor) -> None:
        p.setPen(QPen(ink, 1.9, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(cx - 5.0, cy), QPointF(cx + 5.0, cy))
        p.drawLine(QPointF(cx, cy - 5.0), QPointF(cx, cy + 5.0))

    @staticmethod
    def _paint_close(p: QPainter, cx: float, cy: float, ink: QColor) -> None:
        p.setPen(QPen(ink, 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        r = 4.2
        p.drawLine(QPointF(cx - r, cy - r), QPointF(cx + r, cy + r))
        p.drawLine(QPointF(cx + r, cy - r), QPointF(cx - r, cy + r))


# --------------------------------------------------------------------------- #
# Primary TYPE / countdown / STOP pill
# --------------------------------------------------------------------------- #


class TypeButton(QAbstractButton):
    """Rounded pill: ``TYPE ►`` -> countdown digits -> ``STOP ■``."""

    MODES = ("ready", "countdown", "stop")

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._mode = "ready"
        self._label = "TYPE ►"
        self._hover = False
        self.setFixedSize(96, 30)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setAccessibleName("Start typing")
        self.setToolTip("Start typing (F8) · Ctrl+Enter")
        self._ready_font = mono_font(11, bold=True, spacing=1.1)
        self._count_font = mono_font(12, bold=True, spacing=0.9)

    @property
    def mode(self) -> str:
        return self._mode

    def set_mode(self, mode: str, label: str | None = None) -> None:
        if mode not in self.MODES:
            raise ValueError(f"Unknown type-button mode: {mode!r}")
        if mode == "ready":
            label = "TYPE ►"
        elif mode == "stop":
            label = "STOP ■"
        elif label is None and self._mode != "countdown":
            label = "TYPE ►"
        new_label = label if label is not None else self._label
        if (mode, new_label) != (self._mode, self._label):
            self._mode, self._label = mode, new_label
            self.setAccessibleName(new_label)
            self.update()

    def enterEvent(self, event) -> None:  # noqa: N802
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802
        del event
        p = QPainter(self)
        _aa(p)
        w, h = float(self.width()), float(self.height())
        rect = QRectF(0.75, 0.75, w - 1.5, h - 1.5)
        radius = rect.height() / 2.0

        if self._mode == "ready":
            if self.isDown():
                fill = QColor(TINT)
            elif self._hover:
                fill = mix(PAPER, TINT, 0.72)
            else:
                fill = QColor(PAPER)
            border = QColor(INK if self._hover else BORDER)
            text = QColor(INK)
            font = self._ready_font
        elif self._mode == "countdown":
            fill = QColor(INK)
            if self._hover or self.isDown():
                fill = mix(INK, TERRACOTTA, 0.12)
            border = QColor(INK)
            text = QColor(CREAM)
            font = self._count_font
        else:  # stop
            fill = QColor(TERRACOTTA)
            if self.isDown():
                fill = mix(TERRACOTTA, CREAM, 0.25)
            elif self._hover:
                fill = mix(TERRACOTTA, INK, 0.14)
            border = QColor(TERRACOTTA)
            text = QColor(INK)
            font = self._ready_font

        p.setPen(QPen(border, 1.0))
        p.setBrush(fill)
        p.drawRoundedRect(rect, radius, radius)

        # Subtle inner highlight along the top edge for the active fill.
        if self._mode in ("countdown", "stop") and self.isEnabled():
            p.setPen(QPen(qcolor(INK, 40), 1.0))
            p.drawLine(QPointF(14, 2.4), QPointF(w - 14, 2.4))

        p.setFont(font)
        p.setPen(text)
        p.drawText(QRectF(0, 0, w, h - 0.5), int(Qt.AlignmentFlag.AlignCenter), self._label)
        p.end()


# --------------------------------------------------------------------------- #
# Status pill (UNLIMITED · ∞ / TYPING · 42% / ARMED · 3S)
# --------------------------------------------------------------------------- #


class StatusPill(QWidget):
    """Bold uppercase monospace badge with an ink border and dynamic text."""

    TONES = ("idle", "armed", "typing", "done", "error")

    def __init__(self, text: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._text = text
        self._tone = "idle"
        self._font = mono_font(10, bold=True, spacing=1.15)
        self.setFixedHeight(26)
        self.setMinimumWidth(132)
        self.setFixedWidth(132)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAccessibleName("Status")

    @property
    def text(self) -> str:
        return self._text

    @property
    def tone(self) -> str:
        return self._tone

    def set_state(self, text: str, tone: str = "idle") -> None:
        if tone not in self.TONES:
            tone = "idle"
        if (text, tone) != (self._text, self._tone):
            self._text, self._tone = str(text), tone
            self.setAccessibleName(f"Status: {self._text}")
            self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        del event
        p = QPainter(self)
        _aa(p)
        w, h = float(self.width()), float(self.height())
        rect = QRectF(0.75, 0.75, w - 1.5, h - 1.5)
        radius = rect.height() / 2.0
        if self._tone == "armed":
            bg, fg, border = QColor(TINT), QColor(INK), QColor(TERRACOTTA)
        elif self._tone == "typing":
            bg, fg, border = QColor(TERRACOTTA), QColor(INK), QColor(TERRACOTTA)
        elif self._tone == "done":
            bg, fg, border = QColor(INK), QColor(CREAM), QColor(INK)
        elif self._tone == "error":
            bg, fg, border = QColor(ERROR_BG), QColor(INK), QColor(TERRACOTTA)
        else:
            bg, fg, border = QColor(PAPER), QColor(INK), QColor(BORDER)
        p.setPen(QPen(border, 1.25))
        p.setBrush(bg)
        p.drawRoundedRect(rect, radius, radius)
        p.setFont(self._font)
        p.setPen(fg)
        p.drawText(QRectF(0, 0, w, h - 0.5), int(Qt.AlignmentFlag.AlignCenter), self._text)
        p.end()


# --------------------------------------------------------------------------- #
# Raised drag tab with five dots
# --------------------------------------------------------------------------- #


def notch_border_color(fill: QColor) -> QColor:
    """Return a subtle contrasting border color for any user-chosen notch color."""
    lum = 0.299 * fill.red() + 0.587 * fill.green() + 0.114 * fill.blue()
    if lum < 45:
        return QColor(min(255, fill.red() + 34), min(255, fill.green() + 34), min(255, fill.blue() + 40))
    if lum < 160:
        return fill.lighter(135)
    return fill.darker(130)


class DragTab(QWidget):
    """Raised top-centre handle used to drag the notch; double-click recenters."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._hover = False
        self._fill_color = QColor(CREAM)
        self.setFixedSize(TAB_WIDTH, int(PANEL_TOP + 11))
        self.setCursor(Qt.CursorShape.SizeAllCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setToolTip("Drag to move · double-click to re-center")
        self.setAccessibleName("Drag handle")

    def set_fill_color(self, color_hex: str) -> None:
        c = QColor(color_hex)
        if c.isValid():
            self._fill_color = c
            self.update()

    def enterEvent(self, event) -> None:  # noqa: N802
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover = False
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            host = self.window()
            starter = getattr(host, "begin_window_drag", None)
            if callable(starter):
                event.accept()
                starter()
                return
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            host = self.window()
            recenter = getattr(host, "recenter_window", None)
            if callable(recenter):
                event.accept()
                recenter()
                return
        super().mouseDoubleClickEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802
        del event
        p = QPainter(self)
        _aa(p)
        w = float(self.width())
        h = float(self.height())
        top_r = 10.0

        path = QPainterPath()
        path.moveTo(0.0, h)
        path.lineTo(0.0, top_r)
        path.quadTo(0.0, 0.0, top_r, 0.0)
        path.lineTo(w - top_r, 0.0)
        path.quadTo(w, 0.0, w, top_r)
        path.lineTo(w, h)
        # Close along the bottom so the fill covers the panel border seam.
        path.closeSubpath()

        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(self._fill_color)
        p.drawPath(path)

        # Ink stroke: sides + rounded top only (open at the bottom).
        stroke = QPainterPath()
        stroke.moveTo(0.75, h)
        stroke.lineTo(0.75, top_r)
        stroke.quadTo(0.75, 0.75, top_r, 0.75)
        stroke.lineTo(w - top_r, 0.75)
        stroke.quadTo(w - 0.75, 0.75, w - 0.75, top_r)
        stroke.lineTo(w - 0.75, h)
        p.setPen(QPen(notch_border_color(self._fill_color), 1.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(stroke)

        # Five small dots.
        cx = w / 2.0
        cy = 6.2
        gap = 5.0
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(MUTED if not self._hover else TERRACOTTA))
        for i in range(-2, 3):
            p.drawEllipse(QPointF(cx + i * gap, cy), 1.25, 1.25)
        p.end()


# --------------------------------------------------------------------------- #
# Slider
# --------------------------------------------------------------------------- #


class RetroSlider(QSlider):
    """QSlider with a 1px grey track, terracotta fill and 10x10 ink square thumb."""

    THUMB = 10.0
    MARGIN = 6.0

    def __init__(
        self,
        minimum: int,
        maximum: int,
        value: int,
        *,
        step: int = 1,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(Qt.Orientation.Horizontal, parent)
        self._hover = False
        self.setRange(int(minimum), int(maximum))
        self.setSingleStep(int(step))
        self.setPageStep(int(step) * 5)
        self.setValue(max(int(minimum), min(int(maximum), int(value))))
        self.setFixedHeight(28)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setMouseTracking(True)
        self.valueChanged.connect(self.update)

    # -- geometry -------------------------------------------------------------
    def _track_span(self) -> tuple[float, float]:
        return self.MARGIN, max(self.MARGIN + 1.0, float(self.width()) - self.MARGIN)

    def _value_to_x(self, value: int) -> float:
        x0, x1 = self._track_span()
        lo, hi = self.minimum(), self.maximum()
        if hi <= lo:
            return x0
        t = (float(value) - lo) / float(hi - lo)
        return x0 + t * (x1 - x0)

    def _x_to_value(self, x: float) -> int:
        x0, x1 = self._track_span()
        lo, hi = self.minimum(), self.maximum()
        t = max(0.0, min(1.0, (float(x) - x0) / (x1 - x0)))
        raw = lo + t * (hi - lo)
        step = max(1, self.singleStep())
        snapped = lo + round((raw - lo) / step) * step
        return int(max(lo, min(hi, snapped)))

    def _update_from_x(self, x: float) -> None:
        self.setValue(self._x_to_value(x))

    # -- interaction ----------------------------------------------------------
    def enterEvent(self, event) -> None:  # noqa: N802
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover = False
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self.isEnabled():
            self.setSliderDown(True)
            self._update_from_x(event.position().x())
            self.setFocus(Qt.FocusReason.MouseFocusReason)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if self.isSliderDown() and (event.buttons() & Qt.MouseButton.LeftButton):
            self._update_from_x(event.position().x())
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self.isSliderDown():
            self._update_from_x(event.position().x())
            self.setSliderDown(False)
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def wheelEvent(self, event: QWheelEvent) -> None:  # noqa: N802
        if not self.isEnabled():
            event.ignore()
            return
        delta = event.angleDelta().y()
        if delta == 0:
            delta = event.pixelDelta().y()
        if delta != 0:
            steps = int(delta / 120) if abs(delta) >= 120 else (1 if delta > 0 else -1)
            self.setValue(self.value() + steps * self.singleStep())
            event.accept()
            return
        event.ignore()

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802
        key = event.key()
        step = self.singleStep()
        value = self.value()
        if key in (Qt.Key.Key_Left, Qt.Key.Key_Down):
            self.setValue(value - step)
        elif key in (Qt.Key.Key_Right, Qt.Key.Key_Up):
            self.setValue(value + step)
        elif key == Qt.Key.Key_PageDown:
            self.setValue(value - self.pageStep())
        elif key == Qt.Key.Key_PageUp:
            self.setValue(value + self.pageStep())
        elif key == Qt.Key.Key_Home:
            self.setValue(self.minimum())
        elif key == Qt.Key.Key_End:
            self.setValue(self.maximum())
        else:
            super().keyPressEvent(event)
            return
        event.accept()

    # -- painting -------------------------------------------------------------
    def paintEvent(self, event) -> None:  # noqa: N802
        del event
        p = QPainter(self)
        _aa(p)
        w, h = float(self.width()), float(self.height())
        cy = h / 2.0
        x0, x1 = self._track_span()
        cx = self._value_to_x(self.value())
        enabled = self.isEnabled()

        # Focus / hover halo behind the thumb.
        if enabled and (self.hasFocus() or self._hover or self.isSliderDown()):
            halo = QRectF(cx - 8.0, cy - 8.0, 16.0, 16.0)
            p.setPen(Qt.PenStyle.NoPen)
            if self.hasFocus():
                p.setBrush(mix(CREAM, TINT, 0.85))
                p.drawRoundedRect(halo, 3.5, 3.5)
            p.setPen(QPen(qcolor(INK, 70) if self.hasFocus() else qcolor(TERRACOTTA, 90), 1.0))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(halo.adjusted(0.5, 0.5, -0.5, -0.5), 3.0, 3.0)

        # Track (1px warm gray line).
        p.setPen(QPen(qcolor(TRACK_GRAY if enabled else RULE), 1.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(x0, cy), QPointF(x1, cy))

        # Active terracotta progress.
        if cx > x0 + 0.2:
            p.setPen(QPen(qcolor(TERRACOTTA if enabled else MUTED), 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawLine(QPointF(x0, cy), QPointF(cx, cy))

        # 10x10 ink square thumb.
        t = self.THUMB / 2.0
        thumb = QRectF(cx - t, cy - t, self.THUMB, self.THUMB)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(INK if enabled else MUTED))
        p.drawRoundedRect(thumb, 1.0, 1.0)
        p.end()


# --------------------------------------------------------------------------- #
# Checkbox
# --------------------------------------------------------------------------- #


class SquareCheck(QAbstractButton):
    """14x14 square checkbox: ink border, terracotta fill and white check."""

    BOX = 14.0

    def __init__(self, parent: QWidget | None = None, *, tooltip: str = "") -> None:
        super().__init__(parent)
        self._hover = False
        self.setCheckable(True)
        self.setFixedSize(22, 22)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        if tooltip:
            self.setToolTip(tooltip)
        self.toggled.connect(self.update)

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(22, 22)

    def enterEvent(self, event) -> None:  # noqa: N802
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802
        del event
        p = QPainter(self)
        _aa(p)
        cx, cy = self.width() / 2.0, self.height() / 2.0
        box = QRectF(cx - self.BOX / 2.0, cy - self.BOX / 2.0, self.BOX, self.BOX)
        enabled = self.isEnabled()
        checked = self.isChecked()
        pressed = self.isDown()

        if self.hasFocus():
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(qcolor(TINT, 130))
            p.drawRoundedRect(QRectF(1.0, 1.0, self.width() - 2.0, self.height() - 2.0), 4.0, 4.0)

        if not enabled:
            fill = QColor(mix(CREAM, PAPER_DEEP, 0.5))
            border = QColor(RULE)
        elif checked:
            fill = QColor(TERRACOTTA)
            if pressed:
                fill = mix(TERRACOTTA, INK, 0.22)
            elif self._hover:
                fill = mix(TERRACOTTA, INK, 0.1)
            border = QColor(INK)
        else:
            fill = QColor(PAPER_WHITE if not self._hover else TINT)
            if pressed:
                fill = mix(TINT, INK, 0.12)
            border = QColor(INK)

        p.setPen(QPen(border, 1.5))
        p.setBrush(fill)
        p.drawRoundedRect(box.adjusted(0.75, 0.75, -0.75, -0.75), 2.0, 2.0)

        if checked:
            path = QPainterPath()
            path.moveTo(cx - 3.15, cy + 0.15)
            path.lineTo(cx - 1.0, cy + 2.35)
            path.lineTo(cx + 3.35, cy - 2.45)
            pen = QPen(QColor(INK if enabled else MUTED), 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(path)
        p.end()


# --------------------------------------------------------------------------- #
# Segmented control (Human / Robot / Turbo Fast)
# --------------------------------------------------------------------------- #


class SegmentControl(QWidget):
    """Custom-painted segmented selector used for MODE presets."""

    currentChanged = Signal(int)

    def __init__(self, options: Iterable[str], current: int = 0, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._options = [str(o) for o in options]
        if not self._options:
            raise ValueError("SegmentControl needs at least one option")
        self._current = max(0, min(len(self._options) - 1, int(current)))
        self._hover = -1
        self._font = mono_font(10, bold=True, spacing=0.7)
        self.setFixedHeight(30)
        self.setMinimumWidth(240)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)
        self.setAccessibleName("Mode")

    # -- state ----------------------------------------------------------------
    def currentIndex(self) -> int:  # noqa: N802
        return self._current

    def setCurrentIndex(self, index: int, *, emit: bool = False) -> None:  # noqa: N802
        index = max(0, min(len(self._options) - 1, int(index)))
        if index == self._current:
            return
        self._current = index
        self.update()
        if emit:
            self.currentChanged.emit(index)

    def optionCount(self) -> int:
        return len(self._options)

    def _index_at(self, x: float) -> int:
        n = len(self._options)
        w = max(1.0, float(self.width()) - 4.0)
        idx = int((x - 2.0) / (w / n))
        return max(0, min(n - 1, idx))

    # -- events ---------------------------------------------------------------
    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self.isEnabled():
            idx = self._index_at(event.position().x())
            self.setFocus(Qt.FocusReason.MouseFocusReason)
            if idx != self._current:
                self._current = idx
                self.update()
                self.currentChanged.emit(idx)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        idx = self._index_at(event.position().x()) if self.isEnabled() else -1
        if idx != self._hover:
            self._hover = idx
            self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        if self._hover != -1:
            self._hover = -1
            self.update()
        super().leaveEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802
        key = event.key()
        n = len(self._options)
        idx = self._current
        if key in (Qt.Key.Key_Left, Qt.Key.Key_Up):
            idx = (self._current - 1) % n
        elif key in (Qt.Key.Key_Right, Qt.Key.Key_Down):
            idx = (self._current + 1) % n
        elif key == Qt.Key.Key_Home:
            idx = 0
        elif key == Qt.Key.Key_End:
            idx = n - 1
        else:
            super().keyPressEvent(event)
            return
        if idx != self._current:
            self._current = idx
            self.update()
            self.currentChanged.emit(idx)
        event.accept()

    def paintEvent(self, event) -> None:  # noqa: N802
        del event
        p = QPainter(self)
        _aa(p)
        w, h = float(self.width()), float(self.height())
        enabled = self.isEnabled()
        outer = QRectF(0.75, 0.75, w - 1.5, h - 1.5)
        p.setPen(QPen(QColor(INK if enabled else MUTED), 1.2))
        p.setBrush(QColor(PAPER_WHITE))
        p.drawRoundedRect(outer, 8.0, 8.0)

        n = len(self._options)
        inner_x, inner_w = 3.0, w - 6.0
        seg_w = inner_w / n
        p.setFont(self._font)
        fm = QFontMetrics(self._font)

        for i, label in enumerate(self._options):
            x = inner_x + i * seg_w
            cell = QRectF(x, 3.0, seg_w, h - 6.0)
            if i == self._current:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(INK if enabled else MUTED))
                p.drawRoundedRect(cell, 5.5, 5.5)
                p.setPen(QColor(CREAM))
            else:
                if enabled and i == self._hover:
                    p.setPen(Qt.PenStyle.NoPen)
                    p.setBrush(qcolor(TINT, 150))
                    p.drawRoundedRect(cell, 5.5, 5.5)
                p.setPen(QColor(INK if enabled else MUTED))
                # Thin separator between unselected neighbours.
                if i > 0 and i - 1 != self._current:
                    p.setPen(QPen(qcolor(RULE), 1.0))
                    p.drawLine(QPointF(x, 8.0), QPointF(x, h - 8.0))
                p.setPen(QColor(INK if enabled else MUTED))
            text_w = fm.horizontalAdvance(label)
            if text_w > cell.width() - 6:
                label = fm.elidedText(label, Qt.TextElideMode.ElideRight, int(cell.width() - 6))
            p.drawText(cell.translated(0, 0.5), int(Qt.AlignmentFlag.AlignCenter), label)

        if self.hasFocus():
            p.setPen(QPen(qcolor(INK, 110), 1.0, Qt.PenStyle.DotLine))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(QRectF(2.5, 2.5, w - 5.0, h - 5.0), 7.0, 7.0)
        p.end()


# --------------------------------------------------------------------------- #
# Links & outline buttons
# --------------------------------------------------------------------------- #


class TextLink(QAbstractButton):
    """Terracotta editorial link (italic serif or spaced monospace)."""

    def __init__(
        self,
        text: str,
        *,
        serif: bool = False,
        italic: bool = True,
        pixel: int = 13,
        bold: bool = False,
        parent: QWidget | None = None,
        tooltip: str = "",
    ) -> None:
        super().__init__(parent)
        self._text = text
        self._serif = serif
        self._italic = italic
        self._pixel = pixel
        self._bold = bold
        self._hover = False
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        if tooltip:
            self.setToolTip(tooltip)
        self.setAccessibleName(text)

    def _font(self) -> QFont:
        if self._serif:
            return serif_font(self._pixel, italic=self._italic, bold=self._bold)
        return mono_font(self._pixel, bold=True, spacing=0.8)

    def setText(self, text: str) -> None:  # noqa: N802
        self._text = str(text)
        self.setAccessibleName(self._text)
        self.updateGeometry()
        self.update()

    def text(self) -> str:
        return self._text

    def sizeHint(self) -> QSize:  # noqa: N802
        fm = QFontMetricsF(self._font())
        return QSize(int(math.ceil(fm.horizontalAdvance(self._text))) + 4, int(math.ceil(fm.height())) + 4)

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return self.sizeHint()

    def enterEvent(self, event) -> None:  # noqa: N802
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802
        del event
        p = QPainter(self)
        _aa(p)
        font = self._font()
        p.setFont(font)
        fm = QFontMetricsF(font)
        enabled = self.isEnabled()
        if not enabled:
            color = QColor(MUTED)
        elif self.isDown():
            color = QColor(INK)
        elif self._hover:
            color = mix(TERRACOTTA, INK, 0.35)
        else:
            color = QColor(TERRACOTTA)
        p.setPen(color)
        rect = QRectF(0, 0, float(self.width()), float(self.height()))
        baseline_y = (self.height() + fm.ascent() - fm.descent()) / 2.0 - 0.3
        p.drawText(QPointF(2.0, baseline_y), self._text)
        if enabled and (self._hover or self.isDown() or self.hasFocus()):
            width = fm.horizontalAdvance(self._text)
            y = baseline_y + max(1.5, fm.descent() * 0.45)
            p.setPen(QPen(color, 1.0))
            p.drawLine(QPointF(2.0, y), QPointF(2.0 + width, y))
        p.end()


class OutlineButton(QAbstractButton):
    """Rounded outline / solid button with uppercase monospace text."""

    KINDS = ("outline", "solid", "quiet")

    def __init__(
        self,
        text: str,
        *,
        kind: str = "outline",
        height: int = 28,
        pixel: int = 10,
        padding: int = 12,
        radius: float = 7.0,
        parent: QWidget | None = None,
        tooltip: str = "",
    ) -> None:
        super().__init__(parent)
        if kind not in self.KINDS:
            raise ValueError(f"Unknown button kind: {kind!r}")
        self._text = text
        self._kind = kind
        self._radius = radius
        self._padding = padding
        self._font = mono_font(pixel, bold=True, spacing=1.0)
        self._hover = False
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setFixedHeight(height)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        if tooltip:
            self.setToolTip(tooltip)
        self.setAccessibleName(text)

    def setText(self, text: str) -> None:  # noqa: N802
        self._text = str(text)
        self.setAccessibleName(self._text)
        self.updateGeometry()
        self.update()

    def text(self) -> str:
        return self._text

    def set_kind(self, kind: str) -> None:
        if kind not in self.KINDS:
            raise ValueError(f"Unknown button kind: {kind!r}")
        if kind != self._kind:
            self._kind = kind
            self.update()

    def sizeHint(self) -> QSize:  # noqa: N802
        fm = QFontMetricsF(self._font)
        w = int(math.ceil(fm.horizontalAdvance(self._text))) + self._padding * 2 + 2
        return QSize(w, self.height())

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return self.sizeHint()

    def enterEvent(self, event) -> None:  # noqa: N802
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802
        del event
        p = QPainter(self)
        _aa(p)
        w, h = float(self.width()), float(self.height())
        rect = QRectF(0.75, 0.75, w - 1.5, h - 1.5)
        enabled = self.isEnabled()
        pressed = self.isDown()

        if self._kind == "solid":
            if not enabled:
                fill, border, fg = QColor(PAPER_DEEP), QColor(RULE), QColor(MUTED)
            elif pressed:
                fill, border, fg = QColor(INK), QColor(INK), QColor(CREAM)
            elif self._hover:
                fill, border, fg = mix(TERRACOTTA, INK, 0.18), QColor(INK), QColor(CREAM)
            else:
                fill, border, fg = QColor(TERRACOTTA), QColor(INK), QColor(CREAM)
        elif self._kind == "quiet":
            fill = QColor(TINT) if self._hover else QColor(CREAM)
            if pressed:
                fill = mix(TINT, INK, 0.14)
            border = QColor(INK)
            fg = QColor(INK)
        else:  # outline
            if not enabled:
                fill, border, fg = QColor(CREAM), QColor(RULE), QColor(MUTED)
            elif pressed:
                fill, border, fg = QColor(INK), QColor(INK), QColor(CREAM)
            elif self._hover:
                fill, border, fg = QColor(TINT), QColor(INK), QColor(INK)
            else:
                fill, border, fg = QColor(CREAM), QColor(INK), QColor(INK)

        p.setPen(QPen(border, 1.0))
        p.setBrush(fill)
        p.drawRoundedRect(rect, self._radius, self._radius)

        if self.hasFocus() and enabled:
            p.setPen(QPen(qcolor(INK, 110), 1.0, Qt.PenStyle.DotLine))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(QRectF(2.5, 2.5, w - 5.0, h - 5.0), max(2.0, self._radius - 1.5), max(2.0, self._radius - 1.5))

        p.setFont(self._font)
        p.setPen(fg)
        p.drawText(QRectF(0, 0, w, h - 0.5), int(Qt.AlignmentFlag.AlignCenter), self._text)
        p.end()


class Rule(QWidget):
    """1px horizontal rule in the warm stone tone."""

    def __init__(self, parent: QWidget | None = None, color: str = RULE) -> None:
        super().__init__(parent)
        self._color = QColor(color)
        self.setFixedHeight(1)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def paintEvent(self, event) -> None:  # noqa: N802
        del event
        p = QPainter(self)
        p.fillRect(self.rect(), self._color)
        p.end()


# --------------------------------------------------------------------------- #
# Label helpers
# --------------------------------------------------------------------------- #


def _styled_label(text: str, font: QFont, color: str, parent: QWidget | None = None) -> QLabel:
    label = QLabel(text, parent)
    label.setFont(font)
    label.setStyleSheet(f"color: {color}; background: transparent;")
    label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
    return label


def section_label(text: str, parent: QWidget | None = None) -> QLabel:
    """``— § 01 – TYPING`` style muted monospace header."""
    label = _styled_label(text, mono_font(10, bold=True, spacing=1.5), MUTED, parent)
    label.setAccessibleName(text)
    return label


def field_label(text: str, parent: QWidget | None = None) -> QLabel:
    """Uppercase spaced monospace field label (SPEED, ERRORS, REALISM...)."""
    return _styled_label(text, mono_font(11, bold=True, spacing=1.5), INK, parent)


def serif_label(
    text: str,
    *,
    pixel: int = 14,
    italic: bool = True,
    bold: bool = False,
    color: str = INK,
    parent: QWidget | None = None,
) -> QLabel:
    """Editorial serif copy label."""
    label = _styled_label(text, serif_font(pixel, italic=italic, bold=bold), color, parent)
    label.setWordWrap(False)
    return label


class ElidedLabel(QWidget):
    """Single-line label that elides its text with an ellipsis when narrow."""

    def __init__(
        self,
        text: str = "",
        *,
        font: QFont | None = None,
        color: str = INK,
        parent: QWidget | None = None,
        align: Qt.AlignmentFlag = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
    ) -> None:
        super().__init__(parent)
        self._text = text
        self._font = font or serif_font(13, italic=True)
        self._color = QColor(color)
        self._align = align
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

    def setText(self, text: str) -> None:  # noqa: N802
        if text != self._text:
            self._text = text
            self.setAccessibleName(text)
            self.updateGeometry()
            self.update()

    def text(self) -> str:
        return self._text

    def sizeHint(self) -> QSize:  # noqa: N802
        fm = QFontMetrics(self._font)
        return QSize(fm.horizontalAdvance(self._text) + 6, fm.height() + 6)

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        fm = QFontMetrics(self._font)
        return QSize(min(40, fm.horizontalAdvance(self._text)), fm.height() + 6)

    def paintEvent(self, event) -> None:  # noqa: N802
        del event
        p = QPainter(self)
        _aa(p)
        p.setFont(self._font)
        p.setPen(self._color)
        fm = QFontMetrics(self._font)
        text = fm.elidedText(self._text, Qt.TextElideMode.ElideRight, self.width())
        p.drawText(QRect(0, 0, self.width(), self.height()), int(self._align), text)
        p.end()


# --------------------------------------------------------------------------- #
# Inline warning / info bar
# --------------------------------------------------------------------------- #

WARNING_MIN_HEIGHT = 34


class WarningBar(QWidget):
    """Inline error/info strip shown between the top bar and the drawer."""

    dismissed = Signal()
    actionTriggered = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._message = ""
        self._tone = "error"
        self._action = ""
        self._hover_dismiss = False
        self._hover_action = False
        self._dismiss_rect = QRectF()
        self._action_rect = QRectF()
        self._text_font = serif_font(13, italic=False)
        self._action_font = mono_font(9, bold=True, spacing=0.9)
        self._close_font = mono_font(12, bold=True, spacing=0.0)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(WARNING_MIN_HEIGHT)
        self.setMouseTracking(True)
        self.setVisible(False)
        self.setAccessibleName("Notification")

    # -- state ----------------------------------------------------------------
    @property
    def message(self) -> str:
        return self._message

    @property
    def tone(self) -> str:
        return self._tone

    def set_message(self, message: str, tone: str = "error", action: str = "") -> None:
        self._message = str(message or "")
        self._tone = "info" if tone == "info" else "error"
        self._action = str(action or "")
        self.setAccessibleName(f"{self._tone}: {self._message}")
        self.update()

    def clear(self) -> None:
        self._message = ""
        self._action = ""
        self.update()

    def has_message(self) -> bool:
        return bool(self._message)

    # -- geometry -------------------------------------------------------------
    def _right_reserve(self) -> float:
        fm = QFontMetricsF(self._action_font)
        reserve = 30.0  # dismiss "×" hit area + margin
        if self._action:
            reserve += fm.horizontalAdvance(self._action) + 16.0
        return reserve

    def preferred_height(self, width: int) -> int:
        if not self._message:
            return 0
        fm = QFontMetricsF(self._text_font)
        avail = max(60.0, float(width) - 26.0 - self._right_reserve() - 8.0)
        rect = fm.boundingRect(QRectF(0, 0, avail, 2000.0), int(Qt.TextFlag.TextWordWrap) | int(Qt.AlignmentFlag.AlignLeft), self._message)
        return max(WARNING_MIN_HEIGHT, int(math.ceil(rect.height())) + 17)

    def _layout_rects(self) -> None:
        w, h = float(self.width()), float(self.height())
        cy = h / 2.0
        close_size = 22.0
        close_x = w - 10.0 - close_size
        self._dismiss_rect = QRectF(close_x, cy - close_size / 2.0, close_size, close_size)
        if self._action:
            fm = QFontMetricsF(self._action_font)
            aw = fm.horizontalAdvance(self._action) + 8.0
            self._action_rect = QRectF(close_x - 6.0 - aw, cy - 11.0, aw, 22.0)
        else:
            self._action_rect = QRectF()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        pos = event.position()
        hd = self._dismiss_rect.contains(pos)
        ha = self._action_rect.contains(pos) if self._action else False
        if hd != self._hover_dismiss or ha != self._hover_action:
            self._hover_dismiss, self._hover_action = hd, ha
            self.update()
        self.setCursor(Qt.CursorShape.PointingHandCursor if (hd or ha) else Qt.CursorShape.ArrowCursor)
        super().mouseMoveEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover_dismiss = self._hover_action = False
        self.setCursor(Qt.CursorShape.ArrowCursor)
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            pos = event.position()
            if self._dismiss_rect.contains(pos):
                event.accept()
                self.dismissed.emit()
                return
            if self._action and self._action_rect.contains(pos):
                event.accept()
                self.actionTriggered.emit()
                return
        super().mousePressEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802
        del event
        if not self._message:
            return
        self._layout_rects()
        p = QPainter(self)
        _aa(p)
        w, h = float(self.width()), float(self.height())
        rect = QRectF(0.75, 0.75, w - 1.5, h - 1.5)
        error = self._tone == "error"
        p.setPen(QPen(QColor(INK), 1.0))
        p.setBrush(QColor(ERROR_BG if error else INFO_BG))
        p.drawRoundedRect(rect, 8.0, 8.0)

        # Left accent marker.
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(TERRACOTTA if error else MUTED))
        p.drawRoundedRect(QRectF(10.0, 11.0, 4.0, max(8.0, h - 22.0)), 1.0, 1.0)

        # Message.
        text_left = 22.0
        text_w = max(20.0, self._dismiss_rect.left() - text_left - 6.0 - (self._right_reserve() - 30.0))
        p.setFont(self._text_font)
        p.setPen(QColor(INK))
        p.drawText(
            QRectF(text_left, 6.0, text_w, h - 12.0),
            int(Qt.TextFlag.TextWordWrap) | int(Qt.AlignmentFlag.AlignLeft) | int(Qt.AlignmentFlag.AlignVCenter),
            self._message,
        )

        # Optional action link.
        if self._action:
            fm = QFontMetricsF(self._action_font)
            p.setFont(self._action_font)
            color = mix(TERRACOTTA, INK, 0.3) if self._hover_action else QColor(TERRACOTTA)
            p.setPen(color)
            r = self._action_rect
            p.drawText(r.adjusted(4.0, 0.0, -4.0, -0.5), int(Qt.AlignmentFlag.AlignCenter), self._action)
            if self._hover_action:
                y = r.center().y() + fm.height() * 0.34
                p.setPen(QPen(color, 1.0))
                p.drawLine(QPointF(r.left() + 4.0, y), QPointF(r.right() - 4.0, y))

        # Dismiss cross.
        dc = self._dismiss_rect.center()
        cc = mix(INK, TERRACOTTA, 0.85) if self._hover_dismiss else QColor(INK)
        p.setPen(QPen(cc, 1.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(dc.x() - 3.6, dc.y() - 3.6), QPointF(dc.x() + 3.6, dc.y() + 3.6))
        p.drawLine(QPointF(dc.x() + 3.6, dc.y() - 3.6), QPointF(dc.x() - 3.6, dc.y() + 3.6))
        p.end()


# --------------------------------------------------------------------------- #
# Notch text input (auto-growing italic serif)
# --------------------------------------------------------------------------- #


class NotchInput(QPlainTextEdit):
    """Borderless inline input that grows in width and height with its text."""

    metricsChanged = Signal()
    submitRequested = Signal()
    escapePressed = Signal()

    MAX_VISIBLE_LINES = 4
    DOC_MARGIN = 5.0
    WIDTH_PADDING = 24.0  # caret room + scrollbar allowance

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._font = serif_font(15, italic=True)
        self._line_metrics = QFontMetricsF(self._font)
        self.setFont(self._font)
        self.setFrameShape(QPlainTextEdit.Shape.NoFrame)
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        self.setWordWrapMode(self._word_wrap_mode())
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setTabChangesFocus(False)
        self.document().setDocumentMargin(self.DOC_MARGIN)
        self.setPlaceholderText("Paste text to type...")
        self.setAccessibleName("Text to type")
        pal = self.palette()
        pal.setColor(QPalette.ColorRole.Text, QColor(INK))
        pal.setColor(QPalette.ColorRole.PlaceholderText, QColor(MUTED))
        pal.setColor(QPalette.ColorRole.Base, Qt.GlobalColor.transparent)
        pal.setColor(QPalette.ColorRole.Highlight, QColor(TINT))
        pal.setColor(QPalette.ColorRole.HighlightedText, QColor(INK))
        self.setPalette(pal)
        self.setStyleSheet(
            f"""
            QPlainTextEdit {{
                background: transparent;
                border: none;
                color: {INK};
                selection-background-color: {TINT};
                selection-color: {INK};
                padding: 0px;
            }}
            """
        )
        self.setCursorWidth(1)
        self.setMinimumHeight(self._single_line_height())
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.textChanged.connect(self._on_text_changed)

    @staticmethod
    def _word_wrap_mode():
        from PySide6.QtGui import QTextOption

        return QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere

    # -- metrics --------------------------------------------------------------
    def _line_height(self) -> float:
        return float(self._line_metrics.lineSpacing())

    def _single_line_height(self) -> int:
        return int(math.ceil(self._line_height() + 2.0 * self.DOC_MARGIN + 3.0))

    def _max_height(self) -> int:
        return int(math.ceil(self.MAX_VISIBLE_LINES * self._line_height() + 2.0 * self.DOC_MARGIN + 4.0))

    def content_width_hint(self) -> int:
        """Width needed to keep the longest line on one row (unclamped)."""
        text = self.toPlainText()
        if not text:
            return 0
        fm = self._line_metrics
        longest = 0.0
        for line in text.split("\n"):
            longest = max(longest, fm.horizontalAdvance(line))
        return int(math.ceil(longest + self.WIDTH_PADDING + 2.0 * self.DOC_MARGIN))

    def natural_height(self) -> int:
        doc_h = self.document().size().height()
        target = int(math.ceil(doc_h + 3.0))
        return max(self._single_line_height(), min(self._max_height(), target))

    # -- behaviour ------------------------------------------------------------
    def _on_text_changed(self) -> None:
        self.metricsChanged.emit()

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802
        key = event.key()
        mods = event.modifiers()
        ctrl_like = Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.MetaModifier
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and (mods & ctrl_like):
            self.submitRequested.emit()
            event.accept()
            return
        if key == Qt.Key.Key_Escape:
            self.escapePressed.emit()
            event.accept()
            return
        if key == Qt.Key.Key_Tab:
            if self.isReadOnly():
                return
            cursor = self.textCursor()
            cursor.insertText("    ")
            self.setTextCursor(cursor)
            event.accept()
            return
        super().keyPressEvent(event)

    def insertFromMimeData(self, source) -> None:  # noqa: N802
        if self.isReadOnly() or not source.hasText():
            return
        text = source.text()
        text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\t", "    ")
        cursor = self.textCursor()
        cursor.beginEditBlock()
        cursor.insertText(text)
        cursor.endEditBlock()
        self.setTextCursor(cursor)
        self.ensureCursorVisible()

    def set_busy(self, busy: bool) -> None:
        busy = bool(busy)
        if self.isReadOnly() != busy:
            self.setReadOnly(busy)
            self.setCursor(Qt.CursorShape.ArrowCursor if busy else Qt.CursorShape.IBeamCursor)
            self.update()


# --------------------------------------------------------------------------- #
# Python syntax highlighting
# --------------------------------------------------------------------------- #


class PythonHighlighter(QSyntaxHighlighter):
    """Small, dependency-free Python syntax highlighter in the editorial palette."""

    KEYWORDS = (
        "False", "None", "True", "and", "as", "assert", "async", "await", "break",
        "class", "continue", "def", "del", "elif", "else", "except", "finally",
        "for", "from", "global", "if", "import", "in", "is", "lambda", "nonlocal",
        "not", "or", "pass", "raise", "return", "try", "while", "with", "yield",
        "match", "case", "self", "cls",
    )

    def __init__(self, document) -> None:
        super().__init__(document)
        self._rules: list[tuple[QRegularExpression, QTextCharFormat]] = []

        kw = QTextCharFormat()
        kw.setForeground(QColor(TERRACOTTA))
        kw.setFontWeight(QFont.Weight.Bold)
        self._rules.append(
            (QRegularExpression(r"\b(?:" + "|".join(self.KEYWORDS) + r")\b"), kw)
        )

        def_fmt = QTextCharFormat()
        def_fmt.setForeground(QColor(INK))
        def_fmt.setFontWeight(QFont.Weight.Bold)
        self._rules.append((QRegularExpression(r"(?<=\bdef )\w+"), def_fmt))
        self._rules.append((QRegularExpression(r"(?<=\bclass )\w+"), def_fmt))

        deco = QTextCharFormat()
        deco.setForeground(QColor(NUMBER_RUST))
        self._rules.append((QRegularExpression(r"^[ \t]*@\w+(?:\.\w+)*"), deco))

        num = QTextCharFormat()
        num.setForeground(QColor(NUMBER_RUST))
        self._rules.append((QRegularExpression(r"\b(?:0[xX][0-9a-fA-F]+|0[bB][01]+|\d+(?:\.\d*)?(?:[eE][+-]?\d+)?)\b"), num))

        single = QTextCharFormat()
        single.setForeground(QColor(STRING_GREEN))
        self._single_quote = single
        self._rules.append((QRegularExpression(r'"(?:[^"\\]|\\.)*"'), single))
        self._rules.append((QRegularExpression(r"'(?:[^'\\]|\\.)*'"), single))

        comment = QTextCharFormat()
        comment.setForeground(QColor(COMMENT_MUTED))
        comment.setFontItalic(True)
        self._comment_fmt = comment
        self._rules.append((QRegularExpression(r"#[^\n]*"), comment))

        self._triple_double = QRegularExpression('"""')
        self._triple_single = QRegularExpression("'''")
        self._multiline_fmt = QTextCharFormat()
        self._multiline_fmt.setForeground(QColor(STRING_GREEN))

    def highlightBlock(self, text: str) -> None:  # noqa: N802
        for pattern, fmt in self._rules:
            it = pattern.globalMatch(text)
            while it.hasNext():
                match = it.next()
                self.setFormat(match.capturedStart(), match.capturedLength(), fmt)

        self.setCurrentBlockState(0)
        self._apply_multiline(text, self._triple_double, 1, 3)
        self._apply_multiline(text, self._triple_single, 2, 3)

    def _apply_multiline(self, text: str, delimiter: QRegularExpression, state: int, quote_len: int) -> None:
        start = 0
        if self.previousBlockState() == state:
            start = 0
            add = 0
            in_state = True
        else:
            add = 1
            in_state = False
            start = 0

        while start >= 0:
            if in_state:
                end_match = delimiter.match(text, start)
                end_idx = end_match.capturedStart() if end_match.hasMatch() else -1
                if end_idx == -1:
                    self.setCurrentBlockState(state)
                    self.setFormat(0, len(text), self._multiline_fmt)
                    return
                length = end_idx + quote_len - start
                self.setFormat(start, length, self._multiline_fmt)
                start = delimiter.match(text, start + length).capturedStart()
                in_state = False
                add = 0
            else:
                start_match = delimiter.match(text, start)
                start_idx = start_match.capturedStart() if start_match.hasMatch() else -1
                if start_idx == -1:
                    return
                end_match = delimiter.match(text, start_idx + quote_len)
                end_idx = end_match.capturedStart() if end_match.hasMatch() else -1
                if end_idx == -1:
                    self.setCurrentBlockState(state)
                    self.setFormat(start_idx, len(text) - start_idx, self._multiline_fmt)
                    return
                length = end_idx + quote_len - start_idx
                self.setFormat(start_idx, length, self._multiline_fmt)
                start = end_idx + quote_len
        del add


# --------------------------------------------------------------------------- #
# Python code editor with line numbers
# --------------------------------------------------------------------------- #


class _LineNumberArea(QWidget):
    def __init__(self, editor: "PythonCodeEdit") -> None:
        super().__init__(editor)
        self._editor = editor

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(self._editor.line_number_area_width(), 0)

    def paintEvent(self, event) -> None:  # noqa: N802
        self._editor.line_number_area_paint_event(event)


class PythonCodeEdit(QPlainTextEdit):
    """Inline monospace Python editor with gutter, auto-indent and Tab = 4 spaces."""

    INDENT = "    "

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._font = mono_font(12, bold=False, spacing=0.2)
        self.setFont(self._font)
        self.setFrameShape(QPlainTextEdit.Shape.NoFrame)
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.setWordWrapMode(self._no_wrap_mode())
        self.setTabChangesFocus(False)
        self.document().setDocumentMargin(8)
        self.setTabStopDistance(QFontMetricsF(self._font).horizontalAdvance(" ") * 4.0)

        pal = self.palette()
        pal.setColor(QPalette.ColorRole.Text, QColor(INK))
        pal.setColor(QPalette.ColorRole.Base, QColor(PAPER))
        pal.setColor(QPalette.ColorRole.Highlight, QColor(TINT))
        pal.setColor(QPalette.ColorRole.HighlightedText, QColor(INK))
        self.setPalette(pal)
        self.setStyleSheet(
            f"""
            QPlainTextEdit {{
                background: {PAPER};
                color: {INK};
                border: none;
                selection-background-color: {TINT};
                selection-color: {INK};
            }}
            """
        )

        self._line_area = _LineNumberArea(self)
        self._highlighter = PythonHighlighter(self.document())
        self.setAccessibleName("Python plugin editor")

        self.blockCountChanged.connect(self._update_gutter_width)
        self.updateRequest.connect(self._update_line_area)
        self.cursorPositionChanged.connect(self._on_cursor_moved)
        self._update_gutter_width(0)
        self._apply_current_line_highlight()

    @staticmethod
    def _no_wrap_mode():
        from PySide6.QtGui import QTextOption

        return QTextOption.WrapMode.NoWrap

    # -- public helpers -------------------------------------------------------
    def set_text(self, text: str) -> None:
        self.setPlainText(text.replace("\r\n", "\n").replace("\r", "\n"))
        cursor = self.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.Start)
        self.setTextCursor(cursor)
        self._apply_current_line_highlight()

    def text(self) -> str:
        return self.toPlainText()

    # -- gutter ---------------------------------------------------------------
    def _digits(self) -> int:
        return max(2, len(str(max(1, self.blockCount()))))

    def line_number_area_width(self) -> int:
        fm = QFontMetricsF(self._font)
        return int(14.0 + self._digits() * fm.horizontalAdvance("9") + 4.0)

    def _update_gutter_width(self, _count: int = 0) -> None:
        self.setViewportMargins(self.line_number_area_width(), 0, 0, 0)

    def _update_line_area(self, rect: QRect, dy: int) -> None:
        if dy:
            self._line_area.scroll(0, dy)
        else:
            self._line_area.update(0, rect.y(), self._line_area.width(), rect.height())
        if rect.contains(self.viewport().rect()):
            self._update_gutter_width(0)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        cr = self.contentsRect()
        gw = self.line_number_area_width()
        self._line_area.setGeometry(QRect(cr.left(), cr.top(), gw, cr.height()))

    def line_number_area_paint_event(self, event) -> None:
        p = QPainter(self._line_area)
        p.fillRect(event.rect(), QColor(PAPER_DEEP))
        # Thin rule at the gutter's right edge.
        p.setPen(QPen(QColor(RULE), 1.0))
        p.drawLine(self._line_area.width() - 1, event.rect().top(), self._line_area.width() - 1, event.rect().bottom())

        block = self.firstVisibleBlock()
        block_number = block.blockNumber()
        top = round(self.blockBoundingGeometry(block).translated(self.contentOffset()).top())
        bottom = top + round(self.blockBoundingRect(block).height())
        current_line = self.textCursor().blockNumber()
        font = mono_font(10, bold=False, spacing=0.0)
        p.setFont(font)
        while block.isValid() and top <= event.rect().bottom():
            if block.isVisible() and bottom >= event.rect().top():
                number = str(block_number + 1)
                if block_number == current_line:
                    p.setPen(QColor(TERRACOTTA))
                else:
                    p.setPen(QColor(MUTED))
                p.drawText(
                    0,
                    top,
                    self._line_area.width() - 8,
                    self.fontMetrics().height(),
                    int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter),
                    number,
                )
            block = block.next()
            top = bottom
            bottom = top + round(self.blockBoundingRect(block).height())
            block_number += 1
        p.end()

    def _apply_current_line_highlight(self) -> None:
        selection = QTextEditExtraSelection()
        selection.format.setBackground(qcolor(PAPER_WHITE))
        selection.format.setProperty(QTextFormat.Property.FullWidthSelection, True)
        selection.cursor = self.textCursor()
        selection.cursor.clearSelection()
        self.setExtraSelections([selection])

    def _on_cursor_moved(self) -> None:
        self._apply_current_line_highlight()
        self._line_area.update()

    # -- editing --------------------------------------------------------------
    def _leading_ws(self, line: str) -> str:
        return line[: len(line) - len(line.lstrip(" \t"))].replace("\t", self.INDENT)

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802
        key = event.key()
        mods = event.modifiers()

        if key == Qt.Key.Key_Tab and not (mods & Qt.KeyboardModifier.ControlModifier):
            self._indent_selection()
            event.accept()
            return
        if key == Qt.Key.Key_Backtab:
            self._dedent_selection()
            event.accept()
            return
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not (mods & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.MetaModifier)):
            self._insert_newline_with_indent()
            event.accept()
            return
        super().keyPressEvent(event)

    def _indent_selection(self) -> None:
        cursor = self.textCursor()
        if not cursor.hasSelection():
            cursor.insertText(self.INDENT)
            self.setTextCursor(cursor)
            return
        start, end = cursor.selectionStart(), cursor.selectionEnd()
        cursor.beginEditBlock()
        cursor.setPosition(start)
        block = cursor.block()
        last_pos = end
        while block.isValid():
            c = QTextCursor(block)
            c.insertText(self.INDENT)
            if block.position() + block.length() - 1 >= last_pos:
                break
            block = block.next()
        cursor.endEditBlock()

    def _dedent_selection(self) -> None:
        cursor = self.textCursor()
        start, end = (cursor.selectionStart(), cursor.selectionEnd()) if cursor.hasSelection() else (cursor.position(), cursor.position())
        cursor.beginEditBlock()
        cursor.setPosition(start)
        block = cursor.block()
        while block.isValid():
            text = block.text()
            remove = 0
            for ch in text[:4]:
                if ch == " ":
                    remove += 1
                elif ch == "\t":
                    remove = 1
                    break
                else:
                    break
            if remove:
                c = QTextCursor(block)
                c.setPosition(block.position())
                c.setPosition(block.position() + remove, QTextCursor.MoveMode.KeepAnchor)
                c.removeSelectedText()
                if cursor.hasSelection():
                    pass
            if block.position() + block.length() - 1 >= end:
                break
            block = block.next()
        cursor.endEditBlock()

    def _insert_newline_with_indent(self) -> None:
        cursor = self.textCursor()
        cursor.beginEditBlock()
        block_text = cursor.block().text()
        pos_in_block = cursor.positionInBlock()
        before = block_text[:pos_in_block]
        indent = self._leading_ws(before)
        stripped = before.rstrip()
        if stripped.endswith(":"):
            indent += self.INDENT
        elif stripped and self._open_bracket_balance(stripped) > 0:
            indent += self.INDENT
        cursor.insertText("\n" + indent)
        cursor.endEditBlock()
        self.setTextCursor(cursor)
        self.ensureCursorVisible()

    @staticmethod
    def _open_bracket_balance(text: str) -> int:
        balance = 0
        quote = ""
        i = 0
        while i < len(text):
            ch = text[i]
            if quote:
                if ch == "\\":
                    i += 2
                    continue
                if ch == quote:
                    quote = ""
            elif ch in "\"'":
                quote = ch
            elif ch == "#":
                break
            elif ch in "([{":
                balance += 1
            elif ch in ")]}":
                balance -= 1
            i += 1
        return balance


try:  # QTextEdit extra-selection type lives in QtWidgets on PySide6
    from PySide6.QtWidgets import QTextEdit as _QTextEdit
except Exception:  # pragma: no cover
    _QTextEdit = None  # type: ignore


def QTextEditExtraSelection() -> "_QTextEdit.ExtraSelection":  # noqa: N802
    """Factory for a ``QTextEdit.ExtraSelection`` (keeps imports tidy)."""
    assert _QTextEdit is not None
    return _QTextEdit.ExtraSelection()


__all__ = [
    "DragTab",
    "ElidedLabel",
    "IconButton",
    "NotchInput",
    "OutlineButton",
    "PythonCodeEdit",
    "PythonHighlighter",
    "RetroSlider",
    "Rule",
    "SegmentControl",
    "SquareCheck",
    "StatusPill",
    "TextLink",
    "TypeButton",
    "WarningBar",
    "field_label",
    "section_label",
    "serif_label",
]
