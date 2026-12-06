"""Desktop Control panel: Applications, Folders, Websites, System, Media, Windows, and Workspaces."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSlider,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)


class ShortcutsPanel(QWidget):
    """Unified Desktop Control hub for local Windows automation without cluttering the Dashboard."""

    app_added = Signal(str, str)
    app_removed = Signal(str)
    folder_added = Signal(str, str)
    folder_removed = Signal(str)
    website_added = Signal(str, str)
    website_removed = Signal(str)
    workspace_added = Signal(str, str, str, str)  # (name, apps_csv, folders_csv, websites_csv)
    workspace_removed = Signal(str)
    workspace_launch_requested = Signal(str)
    command_requested = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(10)

        header = QLabel("DESKTOP CONTROL")
        header.setObjectName("SectionTitle")
        layout.addWidget(header)

        self._tabs = QTabWidget()
        self._tabs.setStyleSheet(
            "QTabWidget::pane { border: 1px solid rgba(0,229,255,55); border-radius: 10px; background: rgba(13,21,35,200); }"
            "QTabBar::tab { background: #0B1320; color: #93A8C7; padding: 8px 14px; border-top-left-radius: 6px; border-top-right-radius: 6px; margin-right: 2px; }"
            "QTabBar::tab:selected { background: rgba(0,229,255,36); color: #00E5FF; font-weight: 600; }"
        )

        self._tabs.addTab(self._build_apps_tab(), "Applications")
        self._tabs.addTab(self._build_folders_tab(), "Folders")
        self._tabs.addTab(self._build_websites_tab(), "Websites")
        self._tabs.addTab(self._build_system_media_tab(), "System & Media")
        self._tabs.addTab(self._build_windows_tab(), "Windows")
        self._tabs.addTab(self._build_workspaces_tab(), "Workspaces")
        layout.addWidget(self._tabs, 1)

        # Recent action result banner
        res_card = QFrame()
        res_card.setObjectName("GlassPanel")
        res_layout = QHBoxLayout(res_card)
        res_layout.setContentsMargins(12, 8, 12, 8)
        lbl = QLabel("RECENT RESULT:")
        lbl.setStyleSheet("color: #00E5FF; font-weight: 700; font-size: 11px;")
        self._result_lbl = QLabel("Ready for offline Windows control.")
        self._result_lbl.setWordWrap(True)
        res_layout.addWidget(lbl)
        res_layout.addWidget(self._result_lbl, 1)
        layout.addWidget(res_card)

    def _build_apps_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(12, 12, 12, 12)
        row = QHBoxLayout()
        self._app_alias = QLineEdit()
        self._app_alias.setPlaceholderText("Alias (e.g. 'code editor')")
        self._app_path = QLineEdit()
        self._app_path.setPlaceholderText("Executable or .lnk shortcut path")
        browse = QPushButton("Browse...")
        browse.clicked.connect(self._browse_app)
        add_btn = QPushButton("Add App")
        add_btn.setObjectName("PrimaryButton")
        add_btn.clicked.connect(self._on_add_app)
        rm_btn = QPushButton("Remove Selected")
        rm_btn.setObjectName("DangerButton")
        rm_btn.clicked.connect(self._on_remove_app)
        row.addWidget(self._app_alias, 1)
        row.addWidget(self._app_path, 2)
        row.addWidget(browse)
        row.addWidget(add_btn)
        row.addWidget(rm_btn)
        lay.addLayout(row)

        self._apps_table = self._make_table(["Key / Alias", "Target Path", "Source"])
        lay.addWidget(self._apps_table, 1)
        return w

    def _build_folders_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(12, 12, 12, 12)
        row = QHBoxLayout()
        self._fld_alias = QLineEdit()
        self._fld_alias.setPlaceholderText("Alias (e.g. 'projects')")
        self._fld_path = QLineEdit()
        self._fld_path.setPlaceholderText("Folder path")
        browse = QPushButton("Browse...")
        browse.clicked.connect(self._browse_folder)
        add_btn = QPushButton("Add Folder")
        add_btn.setObjectName("PrimaryButton")
        add_btn.clicked.connect(self._on_add_folder)
        rm_btn = QPushButton("Remove Selected")
        rm_btn.setObjectName("DangerButton")
        rm_btn.clicked.connect(self._on_remove_folder)
        row.addWidget(self._fld_alias, 1)
        row.addWidget(self._fld_path, 2)
        row.addWidget(browse)
        row.addWidget(add_btn)
        row.addWidget(rm_btn)
        lay.addLayout(row)

        self._folders_table = self._make_table(["Alias", "Folder Path", "Source"])
        lay.addWidget(self._folders_table, 1)
        return w

    def _build_websites_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(12, 12, 12, 12)
        row = QHBoxLayout()
        self._web_alias = QLineEdit()
        self._web_alias.setPlaceholderText("Alias (e.g. 'docs')")
        self._web_url = QLineEdit()
        self._web_url.setPlaceholderText("https://...")
        add_btn = QPushButton("Add Website")
        add_btn.setObjectName("PrimaryButton")
        add_btn.clicked.connect(self._on_add_website)
        rm_btn = QPushButton("Remove Selected")
        rm_btn.setObjectName("DangerButton")
        rm_btn.clicked.connect(self._on_remove_website)
        row.addWidget(self._web_alias, 1)
        row.addWidget(self._web_url, 2)
        row.addWidget(add_btn)
        row.addWidget(rm_btn)
        lay.addLayout(row)

        self._websites_table = self._make_table(["Key", "HTTPS URL", "Source"])
        lay.addWidget(self._websites_table, 1)
        return w

    def _build_system_media_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(14)

        # Volume
        vol_row = QHBoxLayout()
        vol_row.addWidget(QLabel("Master Volume:"))
        self._vol_slider = QSlider(Qt.Orientation.Horizontal)
        self._vol_slider.setRange(0, 100)
        self._vol_slider.setValue(50)
        set_vol_btn = QPushButton("Apply Volume")
        set_vol_btn.clicked.connect(
            lambda: self.command_requested.emit(f"Set my volume to {self._vol_slider.value()} percent")
        )
        mute_btn = QPushButton("Mute")
        mute_btn.clicked.connect(lambda: self.command_requested.emit("Mute"))
        unmute_btn = QPushButton("Unmute")
        unmute_btn.clicked.connect(lambda: self.command_requested.emit("Unmute"))
        vol_row.addWidget(self._vol_slider, 1)
        vol_row.addWidget(set_vol_btn)
        vol_row.addWidget(mute_btn)
        vol_row.addWidget(unmute_btn)
        lay.addLayout(vol_row)

        # Brightness
        bri_row = QHBoxLayout()
        bri_row.addWidget(QLabel("Screen Brightness:"))
        self._bri_slider = QSlider(Qt.Orientation.Horizontal)
        self._bri_slider.setRange(0, 100)
        self._bri_slider.setValue(80)
        set_bri_btn = QPushButton("Apply Brightness")
        set_bri_btn.clicked.connect(
            lambda: self.command_requested.emit(f"Set brightness to {self._bri_slider.value()} percent")
        )
        bri_row.addWidget(self._bri_slider, 1)
        bri_row.addWidget(set_bri_btn)
        lay.addLayout(bri_row)

        # System info & Session
        sys_row = QHBoxLayout()
        for label, cmd in [
            ("Get Volume", "What is my volume?"),
            ("Battery Status", "Battery status"),
            ("System Uptime", "System uptime"),
            ("Lock PC", "Lock my computer"),
        ]:
            btn = QPushButton(label)
            if label == "Lock PC":
                btn.setObjectName("DangerButton")
            btn.clicked.connect(lambda checked=False, c=cmd: self.command_requested.emit(c))
            sys_row.addWidget(btn)
        lay.addLayout(sys_row)

        # Media
        media_lbl = QLabel("MEDIA PLAYBACK")
        media_lbl.setObjectName("SectionTitle")
        lay.addWidget(media_lbl)
        media_row = QHBoxLayout()
        for label, cmd in [
            ("Previous Track", "Previous track"),
            ("Play / Resume", "Play music"),
            ("Pause", "Pause my music"),
            ("Next Track", "Skip this song"),
        ]:
            btn = QPushButton(label)
            btn.clicked.connect(lambda checked=False, c=cmd: self.command_requested.emit(c))
            media_row.addWidget(btn)
        lay.addLayout(media_row)
        lay.addStretch(1)
        return w

    def _build_windows_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(12)

        grid = QGridLayout()
        actions = [
            ("Minimize All Windows", "Minimize everything"),
            ("Restore Windows", "Restore windows"),
            ("Maximize Active Window", "Maximize window"),
            ("Minimize Active Window", "Minimize window"),
        ]
        for idx, (label, cmd) in enumerate(actions):
            btn = QPushButton(label)
            btn.clicked.connect(lambda checked=False, c=cmd: self.command_requested.emit(c))
            grid.addWidget(btn, idx // 2, idx % 2)
        lay.addLayout(grid)

        sw_row = QHBoxLayout()
        self._switch_input = QLineEdit()
        self._switch_input.setPlaceholderText("Window or application name (e.g. 'Chrome')")
        sw_btn = QPushButton("Switch To Window")
        sw_btn.setObjectName("PrimaryButton")
        sw_btn.clicked.connect(self._on_switch_window)
        sw_row.addWidget(self._switch_input, 1)
        sw_row.addWidget(sw_btn)
        lay.addLayout(sw_row)

        search_row = QHBoxLayout()
        self._search_input = QLineEdit()
        self._search_input.setPlaceholderText("Safe local file search (e.g. 'Find my Python files')")
        search_btn = QPushButton("Search Files")
        search_btn.clicked.connect(self._on_file_search)
        search_row.addWidget(self._search_input, 1)
        search_row.addWidget(search_btn)
        lay.addLayout(search_row)
        lay.addStretch(1)
        return w

    def _build_workspaces_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(12, 12, 12, 12)
        row = QHBoxLayout()
        self._ws_name = QLineEdit()
        self._ws_name.setPlaceholderText("Profile (e.g. 'coding')")
        self._ws_apps = QLineEdit()
        self._ws_apps.setPlaceholderText("Apps CSV (e.g. visual_studio_code, google_chrome)")
        self._ws_folders = QLineEdit()
        self._ws_folders.setPlaceholderText("Folders CSV (e.g. documents)")
        self._ws_webs = QLineEdit()
        self._ws_webs.setPlaceholderText("Websites CSV (optional)")
        add_btn = QPushButton("Save Profile")
        add_btn.setObjectName("PrimaryButton")
        add_btn.clicked.connect(self._on_add_workspace)
        launch_btn = QPushButton("Launch Selected")
        launch_btn.clicked.connect(self._on_launch_workspace)
        rm_btn = QPushButton("Remove")
        rm_btn.setObjectName("DangerButton")
        rm_btn.clicked.connect(self._on_remove_workspace)
        row.addWidget(self._ws_name, 1)
        row.addWidget(self._ws_apps, 2)
        row.addWidget(self._ws_folders, 1)
        row.addWidget(self._ws_webs, 1)
        row.addWidget(add_btn)
        row.addWidget(launch_btn)
        row.addWidget(rm_btn)
        lay.addLayout(row)

        self._ws_table = self._make_table(["Profile", "Configured Items", "Type"])
        lay.addWidget(self._ws_table, 1)
        return w

    @staticmethod
    def _make_table(headers: list[str]) -> QTableWidget:
        tbl = QTableWidget(0, len(headers))
        tbl.setHorizontalHeaderLabels(headers)
        tbl.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        tbl.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        tbl.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        tbl.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        return tbl

    def set_action_result(self, ok: bool, message: str) -> None:
        color = "#00E676" if ok else "#FF5252"
        self._result_lbl.setStyleSheet(f"color: {color}; font-weight: 600;")
        self._result_lbl.setText(message)

    def _browse_app(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Select Application or Shortcut", "", "Applications & Shortcuts (*.exe *.lnk);;All Files (*)"
        )
        if path:
            self._app_path.setText(path)

    def _browse_folder(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "Select Folder")
        if path:
            self._fld_path.setText(path)

    def _on_add_app(self) -> None:
        alias, path = self._app_alias.text().strip(), self._app_path.text().strip()
        if not alias or not path:
            QMessageBox.warning(self, "Missing Input", "Enter both an alias and an application path.")
            return
        self._app_alias.clear()
        self._app_path.clear()
        self.app_added.emit(alias, path)

    def _on_remove_app(self) -> None:
        row = self._apps_table.currentRow()
        if row >= 0:
            self.app_removed.emit(self._apps_table.item(row, 0).text())

    def _on_add_folder(self) -> None:
        alias, path = self._fld_alias.text().strip(), self._fld_path.text().strip()
        if not alias or not path:
            QMessageBox.warning(self, "Missing Input", "Enter both a folder alias and a folder path.")
            return
        self._fld_alias.clear()
        self._fld_path.clear()
        self.folder_added.emit(alias, path)

    def _on_remove_folder(self) -> None:
        row = self._folders_table.currentRow()
        if row >= 0:
            self.folder_removed.emit(self._folders_table.item(row, 0).text())

    def _on_add_website(self) -> None:
        alias, url = self._web_alias.text().strip(), self._web_url.text().strip()
        if not alias or not url.startswith("https://"):
            QMessageBox.warning(self, "Invalid Website", "Enter an alias and a valid https:// URL.")
            return
        self._web_alias.clear()
        self._web_url.clear()
        self.website_added.emit(alias, url)

    def _on_remove_website(self) -> None:
        row = self._websites_table.currentRow()
        if row >= 0:
            self.website_removed.emit(self._websites_table.item(row, 0).text())

    def _on_switch_window(self) -> None:
        q = self._switch_input.text().strip()
        if q:
            self.command_requested.emit(f"Switch to {q}")

    def _on_file_search(self) -> None:
        q = self._search_input.text().strip()
        if q:
            self.command_requested.emit(q if q.lower().startswith(("find", "search")) else f"Find {q}")

    def _on_add_workspace(self) -> None:
        name = self._ws_name.text().strip()
        if not name:
            QMessageBox.warning(self, "Missing Input", "Enter a workspace profile name.")
            return
        self.workspace_added.emit(
            name,
            self._ws_apps.text().strip(),
            self._ws_folders.text().strip(),
            self._ws_webs.text().strip(),
        )
        self._ws_name.clear()
        self._ws_apps.clear()
        self._ws_folders.clear()
        self._ws_webs.clear()

    def _on_launch_workspace(self) -> None:
        row = self._ws_table.currentRow()
        if row >= 0:
            self.workspace_launch_requested.emit(self._ws_table.item(row, 0).text())

    def _on_remove_workspace(self) -> None:
        row = self._ws_table.currentRow()
        if row >= 0:
            self.workspace_removed.emit(self._ws_table.item(row, 0).text())

    def populate(
        self,
        apps: list[tuple[str, str, str]],
        folders: list[tuple[str, str, str]],
        websites: list[tuple[str, str, str]] | None = None,
        workspaces: list[tuple[str, str, str]] | None = None,
    ) -> None:
        self._fill_table(self._apps_table, apps)
        self._fill_table(self._folders_table, folders)
        if websites is not None:
            self._fill_table(self._websites_table, websites)
        if workspaces is not None:
            self._fill_table(self._ws_table, workspaces)

    @staticmethod
    def _fill_table(table: QTableWidget, rows: list[tuple[str, str, str]]) -> None:
        table.setRowCount(0)
        for c0, c1, c2 in rows:
            r = table.rowCount()
            table.insertRow(r)
            table.setItem(r, 0, QTableWidgetItem(c0))
            table.setItem(r, 1, QTableWidgetItem(c1))
            table.setItem(r, 2, QTableWidgetItem(c2))
