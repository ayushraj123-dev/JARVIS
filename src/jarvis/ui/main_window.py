"""Main J.A.R.V.I.S. desktop window assembling navigation, views, telemetry, and controls."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QHBoxLayout,
    QMainWindow,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from jarvis.core.constants import APP_FULL_TITLE
from jarvis.ui.about_panel import AboutPanel
from jarvis.ui.chat_panel import ChatPanel
from jarvis.ui.components.control_bar import ControlBar
from jarvis.ui.components.sidebar import Sidebar
from jarvis.ui.components.telemetry_panel import TelemetryPanel
from jarvis.ui.dashboard import Dashboard
from jarvis.ui.history_panel import HistoryPanel
from jarvis.ui.settings_panel import SettingsPanel
from jarvis.ui.shortcuts_panel import ShortcutsPanel
from jarvis.ui.styles.theme import STYLESHEET
from jarvis.utils.paths import get_assets_dir


class MainWindow(QMainWindow):
    """Primary futuristic J.A.R.V.I.S. desktop console."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(APP_FULL_TITLE)
        self.resize(1280, 820)
        self.setMinimumSize(1024, 680)
        self.setStyleSheet(STYLESHEET)

        icon_path = get_assets_dir() / "icons" / "jarvis.png"
        if icon_path.exists():
            self.setWindowIcon(QIcon(str(icon_path)))

        central = QWidget()
        self.setCentralWidget(central)
        root_layout = QVBoxLayout(central)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # Middle row: Sidebar + Stacked Pages + Telemetry
        body_row = QHBoxLayout()
        body_row.setContentsMargins(0, 0, 0, 0)
        body_row.setSpacing(0)

        self.sidebar = Sidebar()
        body_row.addWidget(self.sidebar)

        self.stack = QStackedWidget()
        self.dashboard = Dashboard()
        self.chat_panel = ChatPanel()
        self.history_panel = HistoryPanel()
        self.shortcuts_panel = ShortcutsPanel()
        self.settings_panel = SettingsPanel()
        self.about_panel = AboutPanel()

        self._page_map = {
            "dashboard": self.dashboard,
            "chat": self.chat_panel,
            "history": self.history_panel,
            "shortcuts": self.shortcuts_panel,
            "settings": self.settings_panel,
            "about": self.about_panel,
        }
        for widget in self._page_map.values():
            self.stack.addWidget(widget)

        body_row.addWidget(self.stack, 1)

        self.telemetry_panel = TelemetryPanel()
        body_row.addWidget(self.telemetry_panel)

        root_layout.addLayout(body_row, 1)

        # Bottom control bar
        self.control_bar = ControlBar()
        root_layout.addWidget(self.control_bar)

        # Navigation wiring
        self.sidebar.page_selected.connect(self.navigate_to)
        self.settings_panel.open_shortcuts_requested.connect(lambda: self.navigate_to("shortcuts"))

        # Global Push-to-Talk shortcut (Ctrl+Space)
        self._ptt_shortcut = QShortcut(QKeySequence("Ctrl+Space"), self)
        self._ptt_shortcut.setContext(Qt.ShortcutContext.ApplicationShortcut)
        self._ptt_shortcut.activated.connect(self.control_bar.toggle_listen_requested.emit)

    def navigate_to(self, page_key: str) -> None:
        widget = self._page_map.get(page_key)
        if widget is not None:
            self.stack.setCurrentWidget(widget)
            self.sidebar.set_active(page_key)
