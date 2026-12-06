"""Application Shortcuts and Folder Aliases management panel."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)


class ShortcutsPanel(QWidget):
    """Manage allowlisted application shortcuts and folder aliases."""

    app_added = Signal(str, str)
    app_removed = Signal(str)
    folder_added = Signal(str, str)
    folder_removed = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(12)

        # Applications section
        app_card = QFrame()
        app_card.setObjectName("GlassPanel")
        app_layout = QVBoxLayout(app_card)
        app_layout.setContentsMargins(12, 12, 12, 12)

        app_title = QLabel("APPROVED APPLICATION LAUNCHERS")
        app_title.setObjectName("SectionTitle")
        app_layout.addWidget(app_title)

        add_app_row = QHBoxLayout()
        self._app_alias = QLineEdit()
        self._app_alias.setPlaceholderText("Alias (e.g. 'code editor')")
        self._app_path = QLineEdit()
        self._app_path.setPlaceholderText("Executable or .lnk shortcut path")
        browse_app = QPushButton("Browse...")
        browse_app.clicked.connect(self._browse_app)
        add_app_btn = QPushButton("Add App")
        add_app_btn.setObjectName("PrimaryButton")
        add_app_btn.clicked.connect(self._on_add_app)
        rm_app_btn = QPushButton("Remove Selected")
        rm_app_btn.setObjectName("DangerButton")
        rm_app_btn.clicked.connect(self._on_remove_app)

        add_app_row.addWidget(self._app_alias, 1)
        add_app_row.addWidget(self._app_path, 2)
        add_app_row.addWidget(browse_app)
        add_app_row.addWidget(add_app_btn)
        add_app_row.addWidget(rm_app_btn)
        app_layout.addLayout(add_app_row)

        self._apps_table = QTableWidget(0, 3)
        self._apps_table.setHorizontalHeaderLabels(["Key / Alias", "Target Path", "Source"])
        self._apps_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self._apps_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self._apps_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self._apps_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        app_layout.addWidget(self._apps_table, 1)
        layout.addWidget(app_card, 1)

        # Folders section
        fld_card = QFrame()
        fld_card.setObjectName("GlassPanel")
        fld_layout = QVBoxLayout(fld_card)
        fld_layout.setContentsMargins(12, 12, 12, 12)

        fld_title = QLabel("APPROVED FOLDER ALIASES")
        fld_title.setObjectName("SectionTitle")
        fld_layout.addWidget(fld_title)

        add_fld_row = QHBoxLayout()
        self._fld_alias = QLineEdit()
        self._fld_alias.setPlaceholderText("Alias (e.g. 'projects')")
        self._fld_path = QLineEdit()
        self._fld_path.setPlaceholderText("Folder path")
        browse_fld = QPushButton("Browse...")
        browse_fld.clicked.connect(self._browse_folder)
        add_fld_btn = QPushButton("Add Folder")
        add_fld_btn.setObjectName("PrimaryButton")
        add_fld_btn.clicked.connect(self._on_add_folder)
        rm_fld_btn = QPushButton("Remove Selected")
        rm_fld_btn.setObjectName("DangerButton")
        rm_fld_btn.clicked.connect(self._on_remove_folder)

        add_fld_row.addWidget(self._fld_alias, 1)
        add_fld_row.addWidget(self._fld_path, 2)
        add_fld_row.addWidget(browse_fld)
        add_fld_row.addWidget(add_fld_btn)
        add_fld_row.addWidget(rm_fld_btn)
        fld_layout.addLayout(add_fld_row)

        self._folders_table = QTableWidget(0, 3)
        self._folders_table.setHorizontalHeaderLabels(["Alias", "Folder Path", "Source"])
        self._folders_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self._folders_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self._folders_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self._folders_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        fld_layout.addWidget(self._folders_table, 1)
        layout.addWidget(fld_card, 1)

    def _browse_app(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Select Application or Shortcut",
            "",
            "Applications & Shortcuts (*.exe *.lnk);;All Files (*)",
        )
        if path:
            self._app_path.setText(path)

    def _browse_folder(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "Select Folder")
        if path:
            self._fld_path.setText(path)

    def _on_add_app(self) -> None:
        alias = self._app_alias.text().strip()
        path = self._app_path.text().strip()
        if not alias or not path:
            QMessageBox.warning(self, "Missing Input", "Enter both an alias and an application path.")
            return
        self._app_alias.clear()
        self._app_path.clear()
        self.app_added.emit(alias, path)

    def _on_remove_app(self) -> None:
        row = self._apps_table.currentRow()
        if row >= 0:
            key = self._apps_table.item(row, 0).text()
            self.app_removed.emit(key)

    def _on_add_folder(self) -> None:
        alias = self._fld_alias.text().strip()
        path = self._fld_path.text().strip()
        if not alias or not path:
            QMessageBox.warning(self, "Missing Input", "Enter both a folder alias and a folder path.")
            return
        self._fld_alias.clear()
        self._fld_path.clear()
        self.folder_added.emit(alias, path)

    def _on_remove_folder(self) -> None:
        row = self._folders_table.currentRow()
        if row >= 0:
            key = self._folders_table.item(row, 0).text()
            self.folder_removed.emit(key)

    def populate(self, apps: list[tuple[str, str, str]], folders: list[tuple[str, str, str]]) -> None:
        self._apps_table.setRowCount(0)
        for key, path, source in apps:
            r = self._apps_table.rowCount()
            self._apps_table.insertRow(r)
            self._apps_table.setItem(r, 0, QTableWidgetItem(key))
            self._apps_table.setItem(r, 1, QTableWidgetItem(path))
            self._apps_table.setItem(r, 2, QTableWidgetItem(source))

        self._folders_table.setRowCount(0)
        for key, path, source in folders:
            r = self._folders_table.rowCount()
            self._folders_table.insertRow(r)
            self._folders_table.setItem(r, 0, QTableWidgetItem(key))
            self._folders_table.setItem(r, 1, QTableWidgetItem(path))
            self._folders_table.setItem(r, 2, QTableWidgetItem(source))
