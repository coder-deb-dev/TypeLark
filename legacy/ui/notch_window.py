"""Floating retro-editorial notch window for AutoTyper."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import (
    QEasingCurve,
    QPoint,
    QPointF,
    QRectF,
    QSize,
    QTimer,
    QVariantAnimation,
    Qt,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QCursor,
    QGuiApplication,
    QPainter,
    QPainterPath,
    QPen,
)
from PySide6.QtWidgets import (
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from core import permissions
from core.config import TOGGLE_CODE, TOGGLE_REALISM
from core.hotkeys import HotkeyListener
from core.plugin_manager import PluginManager
from core.settings import Settings, SettingsStore
from core.typing_engine import TypingWorker
from ui.controls import (
    DragTab,
    IconButton,
    NotchInput,
    Rule,
    StatusPill,
    TypeButton,
    WarningBar,
    notch_border_color,
)
from ui.plugin_drawer import PluginDrawer
from ui.settings_drawer import SettingsDrawer
from ui.theme import (
    BORDER,
    BORDER_WIDTH,
    CREAM,
    INK,
    MUTED,
    PANEL_RADIUS,
    PANEL_TOP,
    SHADOW_DROP,
    TAB_HEIGHT,
    TAB_WIDTH,
    TERRACOTTA,
    mono_font,
)

_MIN_PILL_WIDTH = 640
_DRAWER_WIDTH = 640
_TOP_MARGIN = 6
_NOTCH_COLLAPSED_W = 148
_NOTCH_COLLAPSED_H = 22
_EXPAND_DURATION_MS = 280
_COLLAPSE_DURATION_MS = 220
_HOVER_LEAVE_DELAY_MS = 480


def _open_folder(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    if sys.platform.startswith("win"):
        os.startfile(str(path))  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(path)])
    else:
        subprocess.Popen(["xdg-open", str(path)])


class NotchWindow(QWidget):
    """Frameless, always-on-top retro-editorial notch pill + drawers."""

    quitRequested = Signal()

    def __init__(
        self,
        settings: Settings,
        settings_store: SettingsStore,
        plugin_manager: PluginManager,
        hotkey_listener: HotkeyListener | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._settings = settings
        self._store = settings_store
        self._plugins = plugin_manager
        self._hotkeys = hotkey_listener

        self._active_drawer: str | None = None  # None | "settings" | "plugins"
        self._minimized_to_tab = True
        self._opened_by_hover = False
        self._animating = False
        self._anim_target_open = False
        self._anim_progress = 0.0
        self._anim_center_x = 0
        self._anim_from_size = QSize(_NOTCH_COLLAPSED_W, _NOTCH_COLLAPSED_H)
        self._anim_to_size = QSize(_MIN_PILL_WIDTH, 88)
        self._countdown_left = 0
        self._worker: TypingWorker | None = None
        self._live_wpm = self._settings.wpm
        self._live_percent = 0
        self._dispatch_error = False
        self._warning_action = ""
        self._drag_offset: QPoint | None = None

        self._countdown_timer = QTimer(self)
        self._countdown_timer.setInterval(1000)
        self._countdown_timer.timeout.connect(self._on_countdown_tick)

        self._status_reset_timer = QTimer(self)
        self._status_reset_timer.setSingleShot(True)
        self._status_reset_timer.setInterval(2600)
        self._status_reset_timer.timeout.connect(self._reset_idle_pill)

        self._hover_collapse_timer = QTimer(self)
        self._hover_collapse_timer.setSingleShot(True)
        self._hover_collapse_timer.setInterval(_HOVER_LEAVE_DELAY_MS)
        self._hover_collapse_timer.timeout.connect(self._maybe_auto_collapse)

        self._notch_anim = QVariantAnimation(self)
        self._notch_anim.valueChanged.connect(self._on_notch_anim_step)
        self._notch_anim.finished.connect(self._on_notch_anim_finished)

        flags = (
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setWindowFlags(flags)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setMouseTracking(True)
        self.setWindowTitle("NotchType")

        self._build_ui()
        self._wire_signals()
        self._apply_collapsed_state()
        self.recenter_window()

    # -- UI construction ------------------------------------------------------

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(2, 0, 2, int(SHADOW_DROP) + 2)
        outer.setSpacing(0)

        # Top-center drag tab
        tab_row = QHBoxLayout()
        tab_row.setContentsMargins(0, 0, 0, 0)
        tab_row.addStretch(1)
        self._drag_tab = DragTab(self)
        self._drag_tab.set_fill_color(self._settings.notch_color)
        tab_row.addWidget(self._drag_tab)
        tab_row.addStretch(1)
        outer.addLayout(tab_row)

        # Main card body (sits directly under the raised drag tab)
        self._body = QWidget(self)
        self._body.setStyleSheet("background: transparent;")
        self._body_opacity = QGraphicsOpacityEffect(self._body)
        self._body_opacity.setOpacity(1.0)
        self._body.setGraphicsEffect(self._body_opacity)
        body_layout = QVBoxLayout(self._body)
        body_layout.setContentsMargins(0, 0, 0, 0)
        body_layout.setSpacing(0)

        # Collapsed pill row
        pill_row = QHBoxLayout()
        pill_row.setContentsMargins(12, 8, 10, 8)
        pill_row.setSpacing(8)

        self._gear_btn = IconButton("gear", parent=self._body, tooltip="Settings")
        self._input = NotchInput(self._body)
        self._type_btn = TypeButton(self._body)
        self._braces_btn = IconButton("braces", parent=self._body, tooltip="Python Plugins")
        self._status_pill = StatusPill("", self._body)
        self._status_pill.setVisible(False)
        self._min_btn = IconButton(
            "minimize", parent=self._body, tooltip="Collapse to floating notch"
        )

        pill_row.addWidget(self._gear_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        pill_row.addWidget(self._input, 1, Qt.AlignmentFlag.AlignVCenter)
        pill_row.addWidget(self._type_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        pill_row.addWidget(self._braces_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        pill_row.addWidget(self._status_pill, 0, Qt.AlignmentFlag.AlignVCenter)
        pill_row.addWidget(self._min_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        body_layout.addLayout(pill_row)

        # Inline warning bar
        self._warning_wrap = QWidget(self._body)
        w_layout = QVBoxLayout(self._warning_wrap)
        w_layout.setContentsMargins(14, 4, 14, 6)
        w_layout.setSpacing(0)
        self._warning = WarningBar(self._warning_wrap)
        w_layout.addWidget(self._warning)
        self._warning_wrap.setVisible(False)
        body_layout.addWidget(self._warning_wrap)

        # Drawer separator + drawers
        self._drawer_rule = Rule(self._body)
        self._drawer_rule.setVisible(False)
        body_layout.addWidget(self._drawer_rule)

        self._settings_drawer = SettingsDrawer(self._settings, self._body)
        self._settings_drawer.setVisible(False)
        body_layout.addWidget(self._settings_drawer)

        self._plugin_drawer = PluginDrawer(self._plugins, self._body)
        self._plugin_drawer.setVisible(False)
        body_layout.addWidget(self._plugin_drawer)

        # Bottom-right signature credit (hidden when blank)
        self._credit_lbl = QLabel("", self._body)
        self._credit_lbl.setVisible(False)

        outer.addWidget(self._body)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

    def _wire_signals(self) -> None:
        self._gear_btn.clicked.connect(lambda: self.toggle_drawer("settings"))
        self._braces_btn.clicked.connect(lambda: self.toggle_drawer("plugins"))
        self._min_btn.clicked.connect(lambda: self.collapse_to_tab(animated=True))
        self._type_btn.clicked.connect(self.start_or_stop)

        self._input.metricsChanged.connect(self._sync_layout_size)
        self._input.submitRequested.connect(self.start_typing)
        self._input.escapePressed.connect(self._on_escape)

        self._warning.dismissed.connect(self.clear_warning)
        self._warning.actionTriggered.connect(self._on_warning_action)

        self._settings_drawer.settingsChanged.connect(self._on_settings_changed)
        self._settings_drawer.toggleChanged.connect(self._on_style_toggle_changed)
        self._settings_drawer.openPluginsFolderRequested.connect(self.open_plugins_folder)
        self._settings_drawer.sizeChanged.connect(self._sync_layout_size)

        self._plugin_drawer.openPluginsFolderRequested.connect(self.open_plugins_folder)
        self._plugin_drawer.sizeChanged.connect(self._sync_layout_size)

        self._plugins.toggleStateChanged.connect(self._on_plugin_toggle_changed)

        if self._hotkeys is not None:
            self._hotkeys.startRequested.connect(self.start_typing)
            self._hotkeys.stopRequested.connect(self.stop_typing)
            self._hotkeys.errorOccurred.connect(
                lambda msg: self.show_warning(msg, tone="error")
            )

    # -- Painting -------------------------------------------------------------

    def _notch_fill_color(self) -> QColor:
        c = QColor(self._settings.notch_color)
        return c if c.isValid() else QColor(CREAM)

    def paintEvent(self, event) -> None:  # noqa: N802
        del event
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)

        fill_color = self._notch_fill_color()
        border_color = notch_border_color(fill_color)

        if self._minimized_to_tab and not self._animating:
            # Sleek, blank floating notch pill in the user's chosen color
            w = float(self.width())
            h = float(self.height())
            pill_rect = QRectF(2.0, 1.0, w - 4.0, h - 4.0)
            radius = min(pill_rect.height() / 2.0, 11.0)

            # Soft dark drop shadow
            shadow_path = QPainterPath()
            shadow_path.addRoundedRect(pill_rect.translated(0.0, 2.0), radius, radius)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(0, 0, 0, 120))
            p.drawPath(shadow_path)

            # Notch body
            pill_path = QPainterPath()
            pill_path.addRoundedRect(pill_rect, radius, radius)
            p.setBrush(fill_color)
            p.setPen(QPen(border_color, 1.25))
            p.drawPath(pill_path)

            # Subtle top inner sheen
            p.setPen(QPen(QColor(255, 255, 255, 24), 1.0))
            p.drawLine(
                QPointF(pill_rect.left() + radius, pill_rect.top() + 1.2),
                QPointF(pill_rect.right() - radius, pill_rect.top() + 1.2),
            )
            p.end()
            return

        # Card sits directly below the raised part of the DragTab (or fills height while morphing)
        if self._animating:
            t = self._anim_progress
            card_top = (float(TAB_HEIGHT) - 3.0) * t + 1.0 * (1.0 - t)
            radius = 11.0 * (1.0 - t) + PANEL_RADIUS * t
            shadow_drop = 2.0 * (1.0 - t) + SHADOW_DROP * t
        else:
            card_top = float(TAB_HEIGHT) - 3.0
            radius = PANEL_RADIUS
            shadow_drop = SHADOW_DROP

        card_left = 2.0
        card_w = float(self.width()) - 4.0
        card_h = float(self.height()) - card_top - shadow_drop - 2.0
        if card_w <= 4 or card_h <= 4:
            p.end()
            return

        card_rect = QRectF(card_left, card_top, card_w, card_h)

        # Deep ambient drop shadow
        shadow_rect = QRectF(card_left, card_top + shadow_drop, card_w, card_h)
        shadow_path = QPainterPath()
        shadow_path.addRoundedRect(shadow_rect, radius, radius)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0, 0, 0, 130))
        p.drawPath(shadow_path)

        # Notch card with crisp subtle contrasting border
        card_path = QPainterPath()
        card_path.addRoundedRect(card_rect, radius, radius)
        p.setBrush(fill_color)
        p.setPen(QPen(border_color, BORDER_WIDTH))
        p.drawPath(card_path)

        # Subtle top edge sheen
        p.setPen(QPen(QColor(255, 255, 255, 18), 1.0))
        p.drawLine(
            QPointF(card_rect.left() + radius, card_rect.top() + 1.2),
            QPointF(card_rect.right() - radius, card_rect.top() + 1.2),
        )

        # Blend the bottom seam of the DragTab into the card fill when expanded
        if self._drag_tab.isVisible():
            tab_left = (float(self.width()) - TAB_WIDTH) / 2.0 + BORDER_WIDTH
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(fill_color)
            p.drawRect(QRectF(tab_left, card_top - 1.5, TAB_WIDTH - 2.0 * BORDER_WIDTH, 4.5))

        p.end()

    # -- Hover & smooth notch morph animation ---------------------------------

    def enterEvent(self, event) -> None:  # noqa: N802
        self._hover_collapse_timer.stop()
        if self._minimized_to_tab or (self._animating and not self._anim_target_open):
            self._opened_by_hover = True
            self.restore_from_tab(animated=True)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        if not self._minimized_to_tab:
            self._hover_collapse_timer.start()
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if self._minimized_to_tab and event.button() == Qt.MouseButton.LeftButton:
            self._opened_by_hover = False
            self.restore_from_tab(animated=True)
            event.accept()
            return
        super().mousePressEvent(event)

    def _maybe_auto_collapse(self) -> None:
        if self._minimized_to_tab or self._animating:
            return
        # Never collapse while cursor is still inside the window frame
        if self.frameGeometry().contains(QCursor.pos()):
            return
        # Keep open while typing, drawer is open, warning is showing, or input is focused
        if (
            self._is_busy()
            or self._active_drawer is not None
            or self._warning.has_message()
            or self._input.hasFocus()
        ):
            return
        self.collapse_to_tab(animated=True)

    def _apply_collapsed_state(self) -> None:
        self._minimized_to_tab = True
        self._animating = False
        self._anim_progress = 0.0
        self._drag_tab.setVisible(False)
        self._body.setVisible(False)
        self._body_opacity.setOpacity(0.0)
        self.setFixedSize(_NOTCH_COLLAPSED_W, _NOTCH_COLLAPSED_H)
        self.update()

    def _input_width_for(self, target_w: int) -> int:
        # outer(4) + pill_row margins(22) + gear(28) + type(96) + braces(28) + min(28) + 4 gaps(32) = 238
        reserved = 238
        if not self._status_pill.isHidden():
            # status pill(132) + extra gap(8)
            reserved += 140
        return max(180, target_w - reserved)

    def _set_status_pill(self, text: str, *, tone: str = "idle", visible: bool = True) -> None:
        was_hidden = self._status_pill.isHidden()
        self._status_pill.set_state(text, tone=tone)
        self._status_pill.setVisible(visible)
        if was_hidden != self._status_pill.isHidden():
            self._sync_layout_size()

    def _compute_expanded_size(self) -> QSize:
        target_w = _DRAWER_WIDTH if self._active_drawer else _MIN_PILL_WIDTH
        input_w = self._input_width_for(target_w)
        input_h = self._input.natural_height()
        self._input.setFixedSize(input_w, input_h)

        if self._warning.has_message():
            wh = self._warning.preferred_height(target_w - 32)
            self._warning.setFixedHeight(wh)

        was_tab_vis = self._drag_tab.isVisible()
        was_body_vis = self._body.isVisible()
        self._drag_tab.setVisible(True)
        self._body.setVisible(True)
        self.layout().activate()
        hint = self.layout().sizeHint()
        self._drag_tab.setVisible(was_tab_vis)
        self._body.setVisible(was_body_vis)
        return QSize(target_w, max(hint.height(), 86))

    def _start_notch_animation(self, *, expand: bool) -> None:
        self._hover_collapse_timer.stop()
        if self._notch_anim.state() == QVariantAnimation.State.Running:
            self._notch_anim.stop()

        self._anim_center_x = self.x() + self.width() // 2
        self._anim_from_size = QSize(self.width(), self.height())
        self._anim_target_open = expand
        self._animating = True

        if expand:
            self._minimized_to_tab = False
            self._anim_to_size = self._compute_expanded_size()
            self._drag_tab.setVisible(False)
            self._body.setVisible(True)
            self._body_opacity.setOpacity(0.0)
            self._notch_anim.setDuration(_EXPAND_DURATION_MS)
            self._notch_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
            self._notch_anim.setStartValue(0.0)
            self._notch_anim.setEndValue(1.0)
        else:
            self._anim_to_size = QSize(_NOTCH_COLLAPSED_W, _NOTCH_COLLAPSED_H)
            self._drag_tab.setVisible(False)
            self._notch_anim.setDuration(_COLLAPSE_DURATION_MS)
            self._notch_anim.setEasingCurve(QEasingCurve.Type.InOutCubic)
            self._notch_anim.setStartValue(1.0)
            self._notch_anim.setEndValue(0.0)

        self._notch_anim.start()

    def _on_notch_anim_step(self, value) -> None:
        t = float(value)
        self._anim_progress = t
        if self._anim_target_open:
            frac = t
        else:
            frac = 1.0 - t

        w = int(round(self._anim_from_size.width() + (self._anim_to_size.width() - self._anim_from_size.width()) * frac))
        h = int(round(self._anim_from_size.height() + (self._anim_to_size.height() - self._anim_from_size.height()) * frac))

        self.setFixedSize(max(40, w), max(20, h))
        self.move(self._anim_center_x - self.width() // 2, self.y())

        # Fade body content smoothly in the upper range of the morph so controls never look cramped
        content_alpha = max(0.0, min(1.0, (t - 0.45) / 0.55))
        self._body_opacity.setOpacity(content_alpha)
        if content_alpha <= 0.01 and not self._anim_target_open:
            self._body.setVisible(False)
        self.update()

    def _on_notch_anim_finished(self) -> None:
        self._animating = False
        if self._anim_target_open:
            self._minimized_to_tab = False
            self._anim_progress = 1.0
            self._drag_tab.setVisible(True)
            self._body.setVisible(True)
            self._body_opacity.setOpacity(1.0)
            self._sync_layout_size()
            self.move(self._anim_center_x - self.width() // 2, self.y())
        else:
            self._apply_collapsed_state()
            self.move(self._anim_center_x - self.width() // 2, self.y())
        self.update()

    # -- Window dragging / positioning / collapse -----------------------------

    def begin_window_drag(self) -> None:
        if self._minimized_to_tab:
            self.restore_from_tab(animated=True)
            return
        handle = self.windowHandle()
        if handle is not None and handle.startSystemMove():
            return
        self._drag_offset = QGuiApplication.primaryScreen().availableGeometry().topLeft()

    def recenter_window(self) -> None:
        screen = self.screen() or QGuiApplication.primaryScreen()
        if screen is None:
            return
        geom = screen.availableGeometry()
        x = geom.x() + (geom.width() - self.width()) // 2
        y = geom.y() + _TOP_MARGIN
        self.move(x, y)

    def collapse_to_tab(self, animated: bool = True) -> None:
        if self._minimized_to_tab and not self._animating:
            return
        if self._active_drawer is not None:
            self._active_drawer = None
            self._gear_btn.set_active(False)
            self._braces_btn.set_active(False)
            self._settings_drawer.setVisible(False)
            self._plugin_drawer.setVisible(False)
            self._drawer_rule.setVisible(False)
        self._input.clearFocus()
        if animated and self.isVisible():
            self._start_notch_animation(expand=False)
        else:
            center_x = self.x() + self.width() // 2
            self._apply_collapsed_state()
            self.move(center_x - self.width() // 2, self.y())

    def restore_from_tab(self, animated: bool = True) -> None:
        if not self._minimized_to_tab and not self._animating:
            return
        if animated and self.isVisible():
            self._start_notch_animation(expand=True)
        else:
            center_x = self.x() + self.width() // 2
            self._minimized_to_tab = False
            self._animating = False
            self._drag_tab.setVisible(True)
            self._body.setVisible(True)
            self._body_opacity.setOpacity(1.0)
            self._sync_layout_size()
            self.move(center_x - self.width() // 2, self.y())
            self.update()

    def restore_from_tray(self) -> None:
        self.show()
        if self._minimized_to_tab:
            self.restore_from_tab(animated=True)
        self.raise_()
        self.activateWindow()

    # -- Drawer toggling & sizing ---------------------------------------------

    def toggle_drawer(self, name: str) -> None:
        if self._minimized_to_tab:
            self.restore_from_tab(animated=False)
        if self._active_drawer == name:
            self._active_drawer = None
        else:
            self._active_drawer = name
        self._gear_btn.set_active(self._active_drawer == "settings")
        self._braces_btn.set_active(self._active_drawer == "plugins")
        self._settings_drawer.setVisible(self._active_drawer == "settings")
        self._plugin_drawer.setVisible(self._active_drawer == "plugins")
        self._drawer_rule.setVisible(self._active_drawer is not None)
        self._sync_layout_size()

    def _sync_layout_size(self) -> None:
        if self._minimized_to_tab or self._animating:
            return

        old_center_x = self.x() + self.width() // 2 if self.width() > 0 else None

        target_w = _DRAWER_WIDTH if self._active_drawer else _MIN_PILL_WIDTH
        # Size the inline NotchInput cleanly to fill the remaining pill width
        input_w = self._input_width_for(target_w)
        input_h = self._input.natural_height()
        self._input.setFixedSize(input_w, input_h)

        if self._warning.has_message():
            wh = self._warning.preferred_height(target_w - 32)
            self._warning.setFixedHeight(wh)

        self.layout().activate()
        hint = self.layout().sizeHint()
        self.setFixedSize(target_w, hint.height())

        if old_center_x is not None and self.isVisible():
            self.move(old_center_x - self.width() // 2, self.y())
        self.update()

    # -- Warnings -------------------------------------------------------------

    def show_warning(self, message: str, tone: str = "error", action: str = "") -> None:
        self._warning_action = action
        self._warning.set_message(message, tone=tone, action=action)
        self._warning.setVisible(True)
        self._warning_wrap.setVisible(True)
        if self._minimized_to_tab:
            self.restore_from_tab(animated=True)
        else:
            self._sync_layout_size()

    def clear_warning(self) -> None:
        self._warning_action = ""
        self._warning.clear()
        self._warning.setVisible(False)
        self._warning_wrap.setVisible(False)
        self._sync_layout_size()

    def _on_warning_action(self) -> None:
        if self._warning_action == "Open Settings":
            permissions.open_privacy_settings()

    # -- Settings / plugin sync -----------------------------------------------

    def _on_settings_changed(self, settings: Settings) -> None:
        self._settings = settings
        self._drag_tab.set_fill_color(settings.notch_color)
        self._store.save(settings)
        self.update()

    def _on_style_toggle_changed(self, toggle: str, enabled: bool) -> None:
        self._plugins.set_toggle_state(toggle, enabled)

    def _on_plugin_toggle_changed(self, toggle: str, enabled: bool) -> None:
        self._settings_drawer.set_toggle(toggle, enabled)
        if toggle == TOGGLE_REALISM:
            self._settings.realism = bool(enabled)
        elif toggle == TOGGLE_CODE:
            self._settings.code = bool(enabled)
        self._store.save(self._settings)

    def open_plugins_folder(self) -> None:
        _open_folder(self._plugins.plugin_dir)

    # -- Typing lifecycle -----------------------------------------------------

    def _is_busy(self) -> bool:
        return self._countdown_timer.isActive() or (
            self._worker is not None and self._worker.isRunning()
        )

    def start_or_stop(self) -> None:
        if self._is_busy():
            self.stop_typing()
        else:
            self.start_typing()

    def start_typing(self) -> None:
        if self._is_busy():
            return
        text = self._input.toPlainText()
        if not text:
            self.show_warning("Paste or type some text first.", tone="info")
            return

        if permissions.needs_permission() and not permissions.is_trusted(prompt=True):
            self.show_warning(
                permissions.permission_help(), tone="error", action="Open Settings"
            )
            return

        self.clear_warning()
        self._status_reset_timer.stop()
        self._dispatch_error = False

        delay = int(round(self._settings.start_delay))
        self._input.set_busy(True)
        self._settings_drawer.set_controls_enabled(False)

        if delay <= 0:
            self._launch_worker()
            return

        self._countdown_left = delay
        self._type_btn.set_mode("countdown", f"{self._countdown_left}..")
        self._set_status_pill(f"STARTING · {self._countdown_left}s", tone="armed", visible=True)
        self._countdown_timer.start()

    def _on_countdown_tick(self) -> None:
        self._countdown_left -= 1
        if self._countdown_left <= 0:
            self._countdown_timer.stop()
            self._launch_worker()
            return
        self._type_btn.set_mode("countdown", f"{self._countdown_left}..")
        self._set_status_pill(f"STARTING · {self._countdown_left}s", tone="armed", visible=True)

    def _launch_worker(self) -> None:
        clipboard_text = ""
        cb = QGuiApplication.clipboard()
        if cb is not None:
            clipboard_text = cb.text() or ""

        self._live_wpm = self._settings.wpm
        self._live_percent = 0
        self._type_btn.set_mode("stop")
        self._update_typing_status()

        worker = TypingWorker(
            self._input.toPlainText(),
            wpm=self._settings.wpm,
            error_rate=self._settings.error_rate,
            realism=self._settings.realism,
            speed_ramp_enabled=self._settings.speed_ramp_enabled,
            speed_ramp_wpm=self._settings.speed_ramp_wpm,
            speed_ramp_interval_sec=self._settings.speed_ramp_interval_sec,
            plugins=self._plugins.snapshot(),
            clipboard=clipboard_text,
            parent=self,
        )
        worker.progressChanged.connect(self._on_progress)
        worker.wpmChanged.connect(self._on_wpm_changed)
        worker.pluginFailed.connect(self._on_plugin_failed)
        worker.dispatchFailed.connect(self._on_dispatch_failed)
        worker.runFinished.connect(self._on_run_finished)
        self._worker = worker
        worker.start()

    def stop_typing(self) -> None:
        if self._countdown_timer.isActive():
            self._countdown_timer.stop()
            self._countdown_left = 0
            self._finish_ui_state(tone="idle", text="STOPPED")
            return
        if self._worker is not None and self._worker.isRunning():
            self._worker.request_stop()

    def _update_typing_status(self) -> None:
        if self._settings.speed_ramp_enabled:
            self._set_status_pill(
                f"TYPING · {self._live_percent}% · {self._live_wpm} WPM",
                tone="typing",
                visible=True,
            )
        else:
            self._set_status_pill(f"TYPING · {self._live_percent}%", tone="typing", visible=True)

    def _on_progress(self, percent: int) -> None:
        if self._worker is not None and self._worker.isRunning():
            self._live_percent = percent
            self._update_typing_status()

    def _on_wpm_changed(self, wpm: int) -> None:
        if self._worker is not None and self._worker.isRunning():
            self._live_wpm = wpm
            self._update_typing_status()

    def _on_plugin_failed(self, errors: list[str]) -> None:
        if errors:
            self.show_warning(" · ".join(errors[:2]), tone="error")

    def _on_dispatch_failed(self, message: str) -> None:
        self._dispatch_error = True
        self.show_warning(message, tone="error")

    def _on_run_finished(self, completed: bool, typed: int, total: int) -> None:
        del typed, total
        worker = self._worker
        self._worker = None
        if worker is not None:
            worker.deleteLater()

        if self._dispatch_error:
            self._finish_ui_state(tone="error", text="ERROR")
        elif completed:
            self._finish_ui_state(tone="done", text="DONE · 100%")
        else:
            self._finish_ui_state(tone="idle", text="STOPPED")

    def _finish_ui_state(self, *, tone: str, text: str) -> None:
        self._input.set_busy(False)
        self._settings_drawer.set_controls_enabled(True)
        self._type_btn.set_mode("ready")
        self._set_status_pill(text, tone=tone, visible=True)
        self._status_reset_timer.start()

    def _reset_idle_pill(self) -> None:
        if not self._is_busy():
            self._set_status_pill("", tone="idle", visible=False)

    def _on_escape(self) -> None:
        if self._is_busy():
            self.stop_typing()
        elif self._active_drawer is not None:
            self.toggle_drawer(self._active_drawer)

    def shutdown(self) -> None:
        self._countdown_timer.stop()
        if self._worker is not None and self._worker.isRunning():
            self._worker.request_stop()
            self._worker.wait(1500)
        self._store.save(self._settings)
