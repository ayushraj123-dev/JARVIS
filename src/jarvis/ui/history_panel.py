"""Command & Action History panel."""

from __future__ import annotations

from datetime import datetime
from PySide6.QtWidgets import (
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)


class HistoryPanel(QWidget):
    """Displays timestamped history of interpreted commands and executed actions."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(10)

        header = QHBoxLayout()
        title = QLabel("COMMAND & ACTION HISTORY")
        title.setObjectName("SectionTitle")
        header.addWidget(title)
        header.addStretch(1)

        clear_btn = QPushButton("Clear History")
        clear_btn.clicked.connect(self.clear)
        header.addWidget(clear_btn)
        layout.addLayout(header)

        self._table = QTableWidget(0, 4)
        self._table.setHorizontalHeaderLabels(["Time", "Command / Input", "Intent / Target", "Status"])
        self._table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self._table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self._table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self._table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self._table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        layout.addWidget(self._table, 1)

    def add_entry(self, user_text: str, intent_target: str, status: str) -> None:
        row = 0
        self._table.insertRow(row)
        ts = datetime.now().strftime("%H:%M:%S")
        self._table.setItem(row, 0, QTableWidgetItem(ts))
        self._table.setItem(row, 1, QTableWidgetItem(user_text))
        self._table.setItem(row, 2, QTableWidgetItem(intent_target))
        self._table.setItem(row, 3, QTableWidgetItem(status))

    def clear(self) -> None:
        self._table.setRowCount(0)
