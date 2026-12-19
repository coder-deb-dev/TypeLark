"""Settings drawer for AutoTyper (Typing, Style, Advanced accordion, Footer)."""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QMouseEvent, QPainter, QPen
from PySide6.QtWidgets import (
    QColorDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from core.config import (
    APP_VERSION,
    MAX_ERROR_RATE,
    MAX_SPEED_RAMP_INTERVAL,
    MAX_SPEED_RAMP_WPM,
    MAX_SPEED_WPM,
    MAX_START_DELAY,
    MIN_ERROR_RATE,
    MIN_SPEED_RAMP_INTERVAL,
    MIN_SPEED_RAMP_WPM,
    MIN_SPEED_WPM,
    MIN_START_DELAY,
    PRESETS,
    TOGGLE_CODE,
    TOGGLE_REALISM,
    platform_tag,
)
from core.settings import Settings
from ui.controls import (
    RetroSlider,
    Rule,
    SegmentControl,
    SquareCheck,
    TextLink,
    field_label,
    section_label,
    serif_label,
)
from ui.theme import BORDER, INK, MUTED, PAPER, TERRACOTTA, mono_font, serif_font

_PRESET_KEYS = ("human", "robot", "turbo")

_NOTCH_COLOR_PRESETS = (
    ("Black", "#0A0A0C"),
    ("Midnight", "#0D1629"),
    ("Forest", "#0C1F1A"),
    ("Slate", "#1D2028"),
    ("Wine", "#261018"),
    ("Violet", "#1C112B"),
)


class _ColorSwatch(QWidget):
    """Clickable circular color swatch for picking the notch color."""

    picked = Signal(str)

    def __init__(self, name: str, hex_color: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._hex = hex_color.upper()
        self._selected = False
        self._hover = False
        self.setFixedSize(22, 22)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setToolTip(f"{name} ({self._hex})")

    def hex_color(self) -> str:
        return self._hex

    def set_selected(self, selected: bool) -> None:
        self._selected = bool(selected)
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
        if event.button() == Qt.MouseButton.LeftButton and self.isEnabled():
            self.picked.emit(self._hex)
            event.accept()
            return
        super().mousePressEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802
        del event
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = QRectF(3.0, 3.0, self.width() - 6.0, self.height() - 6.0)
        p.setBrush(QColor(self._hex))
        p.setPen(QPen(QColor("#52525E") if self._hover else QColor(BORDER), 1.25))
        p.drawEllipse(r)

        if self._selected:
            ring = QRectF(1.0, 1.0, self.width() - 2.0, self.height() - 2.0)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(TERRACOTTA), 1.8))
            p.drawEllipse(ring)
        p.end()


class _AccordionHeader(QWidget):
    """Clickable 'Advanced' header with terracotta + / − indicator."""

    toggled = Signal(bool)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._expanded = False
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        row = QHBoxLayout(self)
        row.setContentsMargins(0, 2, 0, 2)
        row.setSpacing(6)

        self._title = serif_label("Advanced", pixel=14, italic=True, color=INK, parent=self)
        self._glyph = QLabel("+", self)
        self._glyph.setFont(mono_font(14, bold=True, spacing=0.0))
        self._glyph.setStyleSheet(f"color: {TERRACOTTA}; background: transparent;")
        self._glyph.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

        row.addWidget(self._title)
        row.addStretch(1)
        row.addWidget(self._glyph)

    @property
    def expanded(self) -> bool:
        return self._expanded

    def set_expanded(self, expanded: bool) -> None:
        expanded = bool(expanded)
        if expanded != self._expanded:
            self._expanded = expanded
            self._glyph.setText("−" if expanded else "+")
            self.toggled.emit(expanded)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.set_expanded(not self._expanded)
            event.accept()
            return
        super().mousePressEvent(event)


class SettingsDrawer(QWidget):
    """Editorial settings panel expanded below the notch pill."""

    settingsChanged = Signal(object)
    toggleChanged = Signal(str, bool)
    openPluginsFolderRequested = Signal()
    sizeChanged = Signal()

    def __init__(self, settings: Settings, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._settings = Settings(
            wpm=settings.wpm,
            error_rate=settings.error_rate,
            realism=settings.realism,
            code=settings.code,
            start_delay=settings.start_delay,
            notch_color=settings.notch_color,
            speed_ramp_enabled=settings.speed_ramp_enabled,
            speed_ramp_wpm=settings.speed_ramp_wpm,
            speed_ramp_interval_sec=settings.speed_ramp_interval_sec,
        )
        self._syncing = False
        self._build_ui()
        self.apply_settings(self._settings)

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 12, 18, 14)
        root.setSpacing(10)

        # -- Section: TYPING --------------------------------------------------
        root.addWidget(section_label("TYPING", self))

        self._speed_slider = RetroSlider(
            MIN_SPEED_WPM, MAX_SPEED_WPM, self._settings.wpm, step=5, parent=self
        )
        self._speed_readout = self._value_label(f"{self._settings.wpm} wpm")
        root.addLayout(self._slider_row("SPEED", self._speed_slider, self._speed_readout))

        self._error_slider = RetroSlider(
            MIN_ERROR_RATE, MAX_ERROR_RATE, self._settings.error_rate, step=1, parent=self
        )
        self._error_readout = self._value_label(f"{self._settings.error_rate}%")
        root.addLayout(self._slider_row("ERRORS", self._error_slider, self._error_readout))

        self._ramp_check = SquareCheck(
            self,
            tooltip="Automatically boost WPM for the set interval, then reset to starting WPM",
        )
        root.addLayout(
            self._check_row("AUTO BOOST", self._ramp_check, "Boost temporarily, then reset")
        )

        self._ramp_body = QWidget(self)
        ramp_layout = QVBoxLayout(self._ramp_body)
        ramp_layout.setContentsMargins(0, 2, 0, 2)
        ramp_layout.setSpacing(8)

        self._ramp_wpm_slider = RetroSlider(
            MIN_SPEED_RAMP_WPM,
            MAX_SPEED_RAMP_WPM,
            self._settings.speed_ramp_wpm,
            step=1,
            parent=self._ramp_body,
        )
        self._ramp_wpm_readout = self._value_label(f"+{self._settings.speed_ramp_wpm} wpm")
        ramp_layout.addLayout(
            self._slider_row("BOOST BY", self._ramp_wpm_slider, self._ramp_wpm_readout)
        )

        interval_row = QHBoxLayout()
        interval_row.setSpacing(12)
        interval_lbl = field_label("EVERY (SEC)", self._ramp_body)
        interval_lbl.setFixedWidth(96)
        self._ramp_interval_spin = QSpinBox(self._ramp_body)
        self._ramp_interval_spin.setRange(MIN_SPEED_RAMP_INTERVAL, MAX_SPEED_RAMP_INTERVAL)
        self._ramp_interval_spin.setSingleStep(5)
        self._ramp_interval_spin.setSuffix(" s")
        self._ramp_interval_spin.setValue(self._settings.speed_ramp_interval_sec)
        self._ramp_interval_spin.setFont(mono_font(10.5, bold=True, spacing=0.5))
        self._ramp_interval_spin.setFixedWidth(92)
        self._ramp_interval_spin.setFixedHeight(26)
        self._ramp_interval_spin.setToolTip(
            "Seconds to wait before boosting and how long the boost lasts (e.g. 40 or 60)"
        )
        self._ramp_interval_spin.setStyleSheet(
            f"QSpinBox {{ background: {PAPER}; color: {INK}; border: 1px solid {BORDER}; "
            f"border-radius: 5px; padding: 0 6px; }}"
            f"QSpinBox:focus {{ border-color: {TERRACOTTA}; }}"
        )
        interval_hint = serif_label(
            "wait & boost duration, then reset", pixel=13, italic=True, color=MUTED, parent=self._ramp_body
        )
        interval_row.addWidget(interval_lbl)
        interval_row.addWidget(self._ramp_interval_spin)
        interval_row.addWidget(interval_hint, 1)
        ramp_layout.addLayout(interval_row)

        self._ramp_body.setVisible(self._settings.speed_ramp_enabled)
        root.addWidget(self._ramp_body)

        root.addWidget(Rule(self))

        # -- Section: STYLE ---------------------------------------------------
        root.addWidget(section_label("STYLE", self))

        self._realism_check = SquareCheck(self, tooltip="Toggle natural pauses and human rhythm")
        root.addLayout(self._check_row("REALISM", self._realism_check, "Human-like pauses"))

        self._code_check = SquareCheck(self, tooltip="Toggle IDE auto-indent compensation")
        root.addLayout(self._check_row("CODE", self._code_check, "For typing in code editors"))

        # Notch color picker row (presets + custom color dialog)
        color_row = QHBoxLayout()
        color_row.setSpacing(8)
        color_lbl = field_label("NOTCH COLOR", self)
        color_lbl.setFixedWidth(96)
        color_row.addWidget(color_lbl)

        self._color_swatches: list[_ColorSwatch] = []
        for name, hex_code in _NOTCH_COLOR_PRESETS:
            sw = _ColorSwatch(name, hex_code, self)
            sw.picked.connect(self._on_notch_color_picked)
            self._color_swatches.append(sw)
            color_row.addWidget(sw)

        self._custom_color_btn = QPushButton("Custom", self)
        self._custom_color_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._custom_color_btn.setFont(mono_font(9.5, bold=True, spacing=0.8))
        self._custom_color_btn.setFixedHeight(22)
        self._custom_color_btn.setToolTip("Pick any custom notch color")
        self._custom_color_btn.setStyleSheet(
            f"QPushButton {{ background: {PAPER}; color: {INK}; border: 1px solid {BORDER}; "
            f"border-radius: 5px; padding: 0 8px; }}"
            f"QPushButton:hover {{ border-color: {TERRACOTTA}; }}"
        )
        self._custom_color_btn.clicked.connect(self._on_custom_color_clicked)
        color_row.addWidget(self._custom_color_btn)
        color_row.addStretch(1)
        root.addLayout(color_row)

        root.addWidget(Rule(self))

        # -- Advanced accordion -----------------------------------------------
        self._adv_header = _AccordionHeader(self)
        root.addWidget(self._adv_header)

        self._adv_body = QWidget(self)
        adv_layout = QVBoxLayout(self._adv_body)
        adv_layout.setContentsMargins(0, 4, 0, 2)
        adv_layout.setSpacing(10)

        mode_row = QHBoxLayout()
        mode_row.setSpacing(12)
        mode_lbl = field_label("MODE", self._adv_body)
        mode_lbl.setFixedWidth(96)
        self._mode_seg = SegmentControl(
            [PRESETS[k]["label"] for k in _PRESET_KEYS], current=0, parent=self._adv_body
        )
        mode_row.addWidget(mode_lbl)
        mode_row.addWidget(self._mode_seg, 1)
        adv_layout.addLayout(mode_row)

        delay_val = int(round(self._settings.start_delay))
        self._delay_slider = RetroSlider(
            int(MIN_START_DELAY), int(MAX_START_DELAY), delay_val, step=1, parent=self._adv_body
        )
        self._delay_readout = self._value_label(f"{delay_val}s")
        adv_layout.addLayout(
            self._slider_row("START DELAY", self._delay_slider, self._delay_readout)
        )

        hotkey_row = QHBoxLayout()
        hotkey_row.setSpacing(12)
        hk_lbl = field_label("HOTKEYS", self._adv_body)
        hk_lbl.setFixedWidth(96)
        hk_val = QLabel("F8 start  ·  Esc stop", self._adv_body)
        hk_val.setFont(mono_font(10, bold=False, spacing=0.8))
        hk_val.setStyleSheet(f"color: {MUTED}; background: transparent;")
        hotkey_row.addWidget(hk_lbl)
        hotkey_row.addWidget(hk_val, 1)
        adv_layout.addLayout(hotkey_row)

        self._adv_body.setVisible(False)
        root.addWidget(self._adv_body)

        root.addWidget(Rule(self))

        # -- Footer -----------------------------------------------------------
        footer = QHBoxLayout()
        footer.setContentsMargins(0, 2, 0, 0)
        footer.setSpacing(8)

        engine_lbl = QLabel("LOCAL · OFFLINE ENGINE", self)
        engine_lbl.setFont(mono_font(9, bold=True, spacing=1.2))
        engine_lbl.setStyleSheet(f"color: {MUTED}; background: transparent;")

        self._open_plugins_link = TextLink(
            "open plugins folder",
            serif=True,
            italic=True,
            pixel=13,
            parent=self,
            tooltip="Open the plugins folder in your file manager",
        )

        ver_lbl = QLabel(f"V{APP_VERSION} · WIN / MAC ({platform_tag()})", self)
        ver_lbl.setFont(mono_font(9, bold=True, spacing=1.1))
        ver_lbl.setStyleSheet(f"color: {MUTED}; background: transparent;")

        footer.addWidget(engine_lbl)
        footer.addStretch(1)
        footer.addWidget(self._open_plugins_link)
        footer.addStretch(1)
        footer.addWidget(ver_lbl)
        root.addLayout(footer)

        # -- Signals ----------------------------------------------------------
        self._speed_slider.valueChanged.connect(self._on_speed_changed)
        self._error_slider.valueChanged.connect(self._on_error_changed)
        self._ramp_check.toggled.connect(self._on_ramp_toggled)
        self._ramp_wpm_slider.valueChanged.connect(self._on_ramp_wpm_changed)
        self._ramp_interval_spin.valueChanged.connect(self._on_ramp_interval_changed)
        self._realism_check.toggled.connect(self._on_realism_toggled)
        self._code_check.toggled.connect(self._on_code_toggled)
        self._adv_header.toggled.connect(self._on_advanced_toggled)
        self._mode_seg.currentChanged.connect(self._on_mode_changed)
        self._delay_slider.valueChanged.connect(self._on_delay_changed)
        self._open_plugins_link.clicked.connect(self.openPluginsFolderRequested.emit)

    def _value_label(self, text: str) -> QLabel:
        lbl = QLabel(text, self)
        lbl.setFont(serif_font(14, italic=True, bold=True))
        lbl.setStyleSheet(f"color: {TERRACOTTA}; background: transparent;")
        lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        lbl.setFixedWidth(64)
        return lbl

    def _slider_row(self, title: str, slider: RetroSlider, readout: QLabel) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(12)
        lbl = field_label(title, self)
        lbl.setFixedWidth(96)
        row.addWidget(lbl)
        row.addWidget(slider, 1)
        row.addWidget(readout)
        return row

    def _check_row(self, title: str, check: SquareCheck, desc: str) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(12)
        lbl = field_label(title, self)
        lbl.setFixedWidth(96)
        copy = serif_label(desc, pixel=14, italic=True, color=INK, parent=self)
        row.addWidget(lbl)
        row.addWidget(check)
        row.addWidget(copy, 1)
        return row

    # -- Public sync API ------------------------------------------------------

    def settings(self) -> Settings:
        return Settings(
            wpm=self._settings.wpm,
            error_rate=self._settings.error_rate,
            realism=self._settings.realism,
            code=self._settings.code,
            start_delay=self._settings.start_delay,
            notch_color=self._settings.notch_color,
            speed_ramp_enabled=self._settings.speed_ramp_enabled,
            speed_ramp_wpm=self._settings.speed_ramp_wpm,
            speed_ramp_interval_sec=self._settings.speed_ramp_interval_sec,
        )

    def apply_settings(self, settings: Settings) -> None:
        self._syncing = True
        try:
            self._settings = Settings(
                wpm=settings.wpm,
                error_rate=settings.error_rate,
                realism=settings.realism,
                code=settings.code,
                start_delay=settings.start_delay,
                notch_color=settings.notch_color,
                speed_ramp_enabled=settings.speed_ramp_enabled,
                speed_ramp_wpm=settings.speed_ramp_wpm,
                speed_ramp_interval_sec=settings.speed_ramp_interval_sec,
            )
            self._speed_slider.setValue(self._settings.wpm)
            self._speed_readout.setText(f"{self._settings.wpm} wpm")
            self._error_slider.setValue(self._settings.error_rate)
            self._error_readout.setText(f"{self._settings.error_rate}%")
            self._ramp_check.setChecked(self._settings.speed_ramp_enabled)
            self._ramp_body.setVisible(self._settings.speed_ramp_enabled)
            self._ramp_wpm_slider.setValue(self._settings.speed_ramp_wpm)
            self._ramp_wpm_readout.setText(f"+{self._settings.speed_ramp_wpm} wpm")
            self._ramp_interval_spin.setValue(self._settings.speed_ramp_interval_sec)
            self._realism_check.setChecked(self._settings.realism)
            self._code_check.setChecked(self._settings.code)
            delay_int = int(round(self._settings.start_delay))
            self._delay_slider.setValue(delay_int)
            self._delay_readout.setText(f"{delay_int}s")
            self._sync_notch_color_swatches()
            self._sync_mode_segment()
        finally:
            self._syncing = False

    def set_toggle(self, toggle: str, enabled: bool) -> None:
        self._syncing = True
        try:
            if toggle == TOGGLE_REALISM:
                self._settings.realism = bool(enabled)
                self._realism_check.setChecked(bool(enabled))
                self._sync_mode_segment()
            elif toggle == TOGGLE_CODE:
                self._settings.code = bool(enabled)
                self._code_check.setChecked(bool(enabled))
        finally:
            self._syncing = False

    def set_controls_enabled(self, enabled: bool) -> None:
        for widget in (
            self._speed_slider,
            self._error_slider,
            self._ramp_check,
            self._ramp_wpm_slider,
            self._ramp_interval_spin,
            self._realism_check,
            self._code_check,
            self._mode_seg,
            self._delay_slider,
        ):
            widget.setEnabled(enabled)

    # -- Slots ----------------------------------------------------------------

    def _sync_mode_segment(self) -> None:
        for idx, key in enumerate(_PRESET_KEYS):
            p = PRESETS[key]
            if (
                self._settings.wpm == p["wpm"]
                and self._settings.error_rate == p["error_rate"]
                and self._settings.realism == p["realism"]
            ):
                self._mode_seg.setCurrentIndex(idx, emit=False)
                return

    def _emit_settings(self) -> None:
        self.settingsChanged.emit(self.settings())

    def _on_speed_changed(self, value: int) -> None:
        self._settings.wpm = int(value)
        self._speed_readout.setText(f"{value} wpm")
        if not self._syncing:
            self._sync_mode_segment()
            self._emit_settings()

    def _on_error_changed(self, value: int) -> None:
        self._settings.error_rate = int(value)
        self._error_readout.setText(f"{value}%")
        if not self._syncing:
            self._sync_mode_segment()
            self._emit_settings()

    def _on_ramp_toggled(self, checked: bool) -> None:
        self._settings.speed_ramp_enabled = bool(checked)
        self._ramp_body.setVisible(bool(checked))
        if not self._syncing:
            self.sizeChanged.emit()
            self._emit_settings()

    def _on_ramp_wpm_changed(self, value: int) -> None:
        self._settings.speed_ramp_wpm = int(value)
        self._ramp_wpm_readout.setText(f"+{value} wpm")
        if not self._syncing:
            self._emit_settings()

    def _on_ramp_interval_changed(self, value: int) -> None:
        self._settings.speed_ramp_interval_sec = int(value)
        if not self._syncing:
            self._emit_settings()

    def _on_realism_toggled(self, checked: bool) -> None:
        self._settings.realism = bool(checked)
        if not self._syncing:
            self._sync_mode_segment()
            self.toggleChanged.emit(TOGGLE_REALISM, bool(checked))
            self._emit_settings()

    def _on_code_toggled(self, checked: bool) -> None:
        self._settings.code = bool(checked)
        if not self._syncing:
            self.toggleChanged.emit(TOGGLE_CODE, bool(checked))
            self._emit_settings()

    def _on_mode_changed(self, index: int) -> None:
        if self._syncing or not (0 <= index < len(_PRESET_KEYS)):
            return
        preset = PRESETS[_PRESET_KEYS[index]]
        self._syncing = True
        try:
            self._settings.wpm = int(preset["wpm"])
            self._settings.error_rate = int(preset["error_rate"])
            self._settings.realism = bool(preset["realism"])
            self._speed_slider.setValue(self._settings.wpm)
            self._speed_readout.setText(f"{self._settings.wpm} wpm")
            self._error_slider.setValue(self._settings.error_rate)
            self._error_readout.setText(f"{self._settings.error_rate}%")
            self._realism_check.setChecked(self._settings.realism)
        finally:
            self._syncing = False
        self.toggleChanged.emit(TOGGLE_REALISM, self._settings.realism)
        self._emit_settings()

    def _on_delay_changed(self, value: int) -> None:
        self._settings.start_delay = float(value)
        self._delay_readout.setText(f"{value}s")
        if not self._syncing:
            self._emit_settings()

    def _on_advanced_toggled(self, expanded: bool) -> None:
        self._adv_body.setVisible(expanded)
        self.sizeChanged.emit()

    def _sync_notch_color_swatches(self) -> None:
        current = self._settings.notch_color.upper()
        matched = False
        for sw in self._color_swatches:
            is_match = sw.hex_color() == current
            sw.set_selected(is_match)
            if is_match:
                matched = True
        border_col = TERRACOTTA if not matched else BORDER
        self._custom_color_btn.setStyleSheet(
            f"QPushButton {{ background: {PAPER}; color: {INK}; border: 1.5px solid {border_col}; "
            f"border-radius: 5px; padding: 0 8px; }}"
            f"QPushButton:hover {{ border-color: {TERRACOTTA}; }}"
        )

    def _on_notch_color_picked(self, hex_color: str) -> None:
        self._settings.notch_color = hex_color.upper()
        self._sync_notch_color_swatches()
        if not self._syncing:
            self._emit_settings()

    def _on_custom_color_clicked(self) -> None:
        chosen = QColorDialog.getColor(
            QColor(self._settings.notch_color),
            self,
            "Choose Notch Color",
        )
        if chosen.isValid():
            self._on_notch_color_picked(chosen.name().upper())
