"""Python Plugins drawer with inline code editor and hot-reload."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from core.plugin_manager import (
    NEW_PLUGIN_TEMPLATE,
    PluginError,
    PluginManager,
    PluginRecord,
)
from ui.controls import (
    ElidedLabel,
    OutlineButton,
    PythonCodeEdit,
    Rule,
    SquareCheck,
    TextLink,
    WarningBar,
    section_label,
)
from ui.theme import INK, MUTED, PAPER_WHITE, RULE, TERRACOTTA, mono_font, serif_font


class PluginDrawer(QWidget):
    """Plugin list + inline Python editor + folder shortcut."""

    openPluginsFolderRequested = Signal()
    sizeChanged = Signal()

    def __init__(self, manager: PluginManager, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._manager = manager
        self._editing_filename: str | None = None
        self._is_new_plugin = False
        self._row_checks: dict[str, SquareCheck] = {}

        self._build_ui()
        self._manager.pluginsReloaded.connect(self.refresh)
        self._manager.pluginEnabledChanged.connect(self._on_plugin_enabled_changed)
        self.refresh()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 12, 18, 14)
        root.setSpacing(10)

        # -- Header -----------------------------------------------------------
        header = QHBoxLayout()
        header.setSpacing(8)
        header.addWidget(section_label("PYTHON PLUGINS", self))
        header.addStretch(1)

        self._reload_btn = OutlineButton(
            "Reload", kind="quiet", height=24, pixel=9, padding=10, parent=self
        )
        self._new_btn = OutlineButton(
            "+ New Plugin", kind="outline", height=24, pixel=9, padding=10, parent=self
        )
        header.addWidget(self._reload_btn)
        header.addWidget(self._new_btn)
        root.addLayout(header)

        # -- Inline notice/error bar ------------------------------------------
        self._notice = WarningBar(self)
        self._notice.dismissed.connect(self._clear_notice)
        root.addWidget(self._notice)

        # -- Scrollable plugin rows -------------------------------------------
        self._scroll = QScrollArea(self)
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        self._scroll.setMaximumHeight(200)

        self._list_host = QWidget()
        self._list_host.setStyleSheet("background: transparent;")
        self._list_layout = QVBoxLayout(self._list_host)
        self._list_layout.setContentsMargins(0, 0, 4, 0)
        self._list_layout.setSpacing(6)
        self._scroll.setWidget(self._list_host)
        root.addWidget(self._scroll)

        # -- Inline editor (hidden until Edit / + New Plugin) -----------------
        self._editor_box = QWidget(self)
        ed_layout = QVBoxLayout(self._editor_box)
        ed_layout.setContentsMargins(0, 4, 0, 2)
        ed_layout.setSpacing(8)

        ed_layout.addWidget(Rule(self._editor_box))

        file_row = QHBoxLayout()
        file_row.setSpacing(8)
        file_lbl = QLabel("FILE", self._editor_box)
        file_lbl.setFont(mono_font(10, bold=True, spacing=1.3))
        file_lbl.setStyleSheet(f"color: {MUTED}; background: transparent;")

        self._filename_input = QLineEdit(self._editor_box)
        self._filename_input.setFont(mono_font(11, bold=False, spacing=0.3))
        self._filename_input.setPlaceholderText("my_plugin.py")
        self._filename_input.setStyleSheet(
            f"""
            QLineEdit {{
                background: {PAPER_WHITE};
                color: {INK};
                border: 1px solid {RULE};
                border-radius: 5px;
                padding: 4px 8px;
            }}
            QLineEdit:focus {{
                border: 1px solid {INK};
            }}
            """
        )
        file_row.addWidget(file_lbl)
        file_row.addWidget(self._filename_input, 1)
        ed_layout.addLayout(file_row)

        self._code_edit = PythonCodeEdit(self._editor_box)
        self._code_edit.setFixedHeight(185)
        ed_layout.addWidget(self._code_edit)

        ed_actions = QHBoxLayout()
        ed_actions.setSpacing(8)
        ed_actions.addStretch(1)
        self._cancel_btn = OutlineButton(
            "Cancel", kind="quiet", height=26, pixel=9, padding=10, parent=self._editor_box
        )
        self._save_btn = OutlineButton(
            "Save & Reload", kind="solid", height=26, pixel=9, padding=12, parent=self._editor_box
        )
        ed_actions.addWidget(self._cancel_btn)
        ed_actions.addWidget(self._save_btn)
        ed_layout.addLayout(ed_actions)

        self._editor_box.setVisible(False)
        root.addWidget(self._editor_box)

        root.addWidget(Rule(self))

        # -- Footer -----------------------------------------------------------
        footer = QHBoxLayout()
        footer.setContentsMargins(0, 2, 0, 0)
        footer.setSpacing(8)

        self._open_folder_link = TextLink(
            "Open ./plugins/ Folder",
            serif=True,
            italic=True,
            pixel=13,
            parent=self,
            tooltip="Open the plugins folder in Explorer / Finder",
        )
        self._count_lbl = QLabel("", self)
        self._count_lbl.setFont(mono_font(9, bold=True, spacing=1.1))
        self._count_lbl.setStyleSheet(f"color: {MUTED}; background: transparent;")

        footer.addWidget(self._open_folder_link)
        footer.addStretch(1)
        footer.addWidget(self._count_lbl)
        root.addLayout(footer)

        # -- Signals ----------------------------------------------------------
        self._reload_btn.clicked.connect(self._on_reload_clicked)
        self._new_btn.clicked.connect(self._on_new_clicked)
        self._cancel_btn.clicked.connect(self._close_editor)
        self._save_btn.clicked.connect(self._on_save_clicked)
        self._open_folder_link.clicked.connect(self.openPluginsFolderRequested.emit)

    # -- List rendering -------------------------------------------------------

    def refresh(self) -> None:
        self._row_checks.clear()
        while self._list_layout.count():
            item = self._list_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

        records = self._manager.records
        if not records:
            empty = QLabel("No plugins found. Click + New Plugin to create one.", self._list_host)
            empty.setFont(serif_font(13, italic=True))
            empty.setStyleSheet(f"color: {MUTED}; background: transparent;")
            self._list_layout.addWidget(empty)
        else:
            for rec in records:
                self._list_layout.addWidget(self._build_row(rec))

        self._list_layout.addStretch(1)

        loaded_count = sum(1 for r in records if r.loaded)
        active_count = sum(1 for r in records if r.enabled and r.loaded)
        self._count_lbl.setText(f"{active_count} ACTIVE · {loaded_count}/{len(records)} LOADED")

        # Adjust scroll height tightly to row count
        row_h = 44
        target_h = min(200, max(54, len(records) * row_h + 8))
        self._scroll.setFixedHeight(target_h)
        self.sizeChanged.emit()

    def _build_row(self, rec: PluginRecord) -> QWidget:
        row_w = QWidget(self._list_host)
        row_w.setStyleSheet("background: transparent;")
        layout = QHBoxLayout(row_w)
        layout.setContentsMargins(0, 2, 0, 2)
        layout.setSpacing(10)

        check = SquareCheck(row_w, tooltip=f"Enable or disable {rec.filename}")
        check.setChecked(rec.enabled)
        check.setEnabled(rec.loaded)
        check.toggled.connect(
            lambda checked, fn=rec.filename: self._manager.set_enabled(fn, checked)
        )
        self._row_checks[rec.filename] = check
        layout.addWidget(check, 0, Qt.AlignmentFlag.AlignVCenter)

        text_col = QVBoxLayout()
        text_col.setContentsMargins(0, 0, 0, 0)
        text_col.setSpacing(1)

        name_lbl = ElidedLabel(
            rec.name,
            font=mono_font(10, bold=True, spacing=1.0),
            color=INK if rec.loaded else TERRACOTTA,
            parent=row_w,
        )
        desc_text = rec.error if rec.error else (rec.description or rec.filename)
        desc_lbl = ElidedLabel(
            desc_text,
            font=serif_font(12, italic=True),
            color=TERRACOTTA if rec.error else MUTED,
            parent=row_w,
        )
        text_col.addWidget(name_lbl)
        text_col.addWidget(desc_lbl)
        layout.addLayout(text_col, 1)

        if rec.has_run_action:
            run_btn = OutlineButton(
                "Run", kind="outline", height=22, pixel=9, padding=8, parent=row_w
            )
            run_btn.clicked.connect(lambda _=False, fn=rec.filename: self._on_run_clicked(fn))
            layout.addWidget(run_btn, 0, Qt.AlignmentFlag.AlignVCenter)

        edit_link = TextLink(
            "Edit",
            serif=True,
            italic=True,
            pixel=13,
            parent=row_w,
            tooltip=f"Edit {rec.filename}",
        )
        edit_link.clicked.connect(lambda _=False, fn=rec.filename: self._open_editor(fn))
        layout.addWidget(edit_link, 0, Qt.AlignmentFlag.AlignVCenter)

        return row_w

    # -- Notices --------------------------------------------------------------

    def _show_notice(self, message: str, tone: str = "info") -> None:
        self._notice.set_message(message, tone=tone)
        self._notice.setVisible(True)
        self._notice.setFixedHeight(self._notice.preferred_height(max(360, self.width() - 36)))
        self.sizeChanged.emit()

    def _clear_notice(self) -> None:
        self._notice.clear()
        self._notice.setVisible(False)
        self.sizeChanged.emit()

    # -- Actions --------------------------------------------------------------

    def _on_plugin_enabled_changed(self, filename: str, enabled: bool) -> None:
        check = self._row_checks.get(filename)
        if check is not None and check.isChecked() != enabled:
            check.blockSignals(True)
            check.setChecked(enabled)
            check.blockSignals(False)
        records = self._manager.records
        loaded_count = sum(1 for r in records if r.loaded)
        active_count = sum(1 for r in records if r.enabled and r.loaded)
        self._count_lbl.setText(f"{active_count} ACTIVE · {loaded_count}/{len(records)} LOADED")

    def _on_reload_clicked(self) -> None:
        self._manager.reload()
        self._show_notice("Plugins reloaded.", tone="info")

    def _on_run_clicked(self, filename: str) -> None:
        ok, msg = self._manager.run_action(filename)
        self._show_notice(msg, tone="info" if ok else "error")

    def _on_new_clicked(self) -> None:
        self._clear_notice()
        self._is_new_plugin = True
        self._editing_filename = None
        self._filename_input.setReadOnly(False)
        self._filename_input.setText("04_custom_plugin.py")
        self._code_edit.set_text(NEW_PLUGIN_TEMPLATE)
        self._editor_box.setVisible(True)
        self._filename_input.setFocus()
        self._filename_input.selectAll()
        self.sizeChanged.emit()

    def _open_editor(self, filename: str) -> None:
        self._clear_notice()
        try:
            source = self._manager.read_source(filename)
        except OSError as exc:
            self._show_notice(f"Could not read {filename}: {exc}", tone="error")
            return
        self._is_new_plugin = False
        self._editing_filename = filename
        self._filename_input.setReadOnly(True)
        self._filename_input.setText(filename)
        self._code_edit.set_text(source)
        self._editor_box.setVisible(True)
        self._code_edit.setFocus()
        self.sizeChanged.emit()

    def _close_editor(self) -> None:
        self._editor_box.setVisible(False)
        self._editing_filename = None
        self._is_new_plugin = False
        self.sizeChanged.emit()

    def _on_save_clicked(self) -> None:
        filename = self._filename_input.text().strip()
        source = self._code_edit.text()
        try:
            record = self._manager.save_plugin(filename, source)
        except PluginError as exc:
            self._show_notice(str(exc), tone="error")
            return
        self._close_editor()
        if record.error:
            self._show_notice(f"Saved {record.filename}, but load failed: {record.error}", tone="error")
        else:
            self._show_notice(f"Saved and reloaded {record.filename}.", tone="info")
