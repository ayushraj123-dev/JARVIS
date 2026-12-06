"""Futuristic dark charcoal & electric cyan/violet Qt stylesheet."""

from __future__ import annotations

STYLESHEET = """
QMainWindow, QDialog {
    background-color: #070B12;
    color: #E2EEFF;
    font-family: "Segoe UI Variable", "Segoe UI", sans-serif;
    font-size: 13px;
}

QWidget {
    color: #E2EEFF;
    font-family: "Segoe UI Variable", "Segoe UI", sans-serif;
}

/* Glass-like panels */
QFrame#GlassPanel, QWidget#GlassPanel {
    background-color: rgba(13, 21, 35, 220);
    border: 1px solid rgba(0, 229, 255, 55);
    border-radius: 12px;
}

QFrame#Sidebar {
    background-color: #090F1A;
    border-right: 1px solid rgba(0, 229, 255, 45);
}

QFrame#TelemetryPanel {
    background-color: #090F1A;
    border-left: 1px solid rgba(0, 229, 255, 45);
}

QFrame#ControlBar {
    background-color: #0A111D;
    border-top: 1px solid rgba(0, 229, 255, 55);
}

/* Navigation buttons */
QPushButton#NavButton {
    background-color: transparent;
    color: #93A8C7;
    border: 1px solid transparent;
    border-radius: 8px;
    padding: 10px 14px;
    text-align: left;
    font-size: 13px;
    font-weight: 500;
}

QPushButton#NavButton:hover {
    background-color: rgba(0, 229, 255, 22);
    color: #E2EEFF;
    border: 1px solid rgba(0, 229, 255, 50);
}

QPushButton#NavButton[active="true"] {
    background-color: rgba(0, 229, 255, 36);
    color: #00E5FF;
    border: 1px solid rgba(0, 229, 255, 130);
    font-weight: 600;
}

/* Primary & Secondary Action Buttons */
QPushButton {
    background-color: rgba(18, 30, 50, 220);
    color: #D8E8FF;
    border: 1px solid rgba(0, 229, 255, 70);
    border-radius: 8px;
    padding: 7px 14px;
    font-weight: 500;
}

QPushButton:hover {
    background-color: rgba(0, 229, 255, 38);
    border: 1px solid #00E5FF;
    color: #FFFFFF;
}

QPushButton:pressed {
    background-color: rgba(0, 229, 255, 65);
}

QPushButton:disabled {
    background-color: rgba(18, 26, 40, 140);
    color: #53647D;
    border: 1px solid rgba(83, 100, 125, 60);
}

QPushButton#PrimaryButton {
    background-color: rgba(0, 229, 255, 45);
    color: #00F0FF;
    border: 1px solid #00E5FF;
    font-weight: 600;
}

QPushButton#PrimaryButton:hover {
    background-color: rgba(0, 229, 255, 75);
    color: #FFFFFF;
}

QPushButton#ListenButton[listening="true"] {
    background-color: rgba(255, 64, 129, 55);
    border: 1px solid #FF4081;
    color: #FF80AB;
    font-weight: 700;
}

QPushButton#DangerButton {
    background-color: rgba(255, 82, 82, 30);
    border: 1px solid rgba(255, 82, 82, 120);
    color: #FF8A80;
}

QPushButton#DangerButton:hover {
    background-color: rgba(255, 82, 82, 65);
    color: #FFFFFF;
}

/* Inputs */
QLineEdit, QTextEdit, QPlainTextEdit, QComboBox, QSpinBox, QDoubleSpinBox {
    background-color: #0B1320;
    color: #E8F1FF;
    border: 1px solid rgba(0, 229, 255, 60);
    border-radius: 8px;
    padding: 7px 10px;
    selection-background-color: rgba(0, 229, 255, 80);
}

QLineEdit:focus, QTextEdit:focus, QComboBox:focus {
    border: 1px solid #00E5FF;
}

QComboBox::drop-down {
    border: none;
    width: 24px;
}

QComboBox QAbstractItemView {
    background-color: #0D1626;
    color: #E8F1FF;
    border: 1px solid #00E5FF;
    selection-background-color: rgba(0, 229, 255, 60);
}

/* Tables & Lists */
QTableWidget, QListWidget {
    background-color: #0B1320;
    border: 1px solid rgba(0, 229, 255, 45);
    border-radius: 8px;
    gridline-color: rgba(0, 229, 255, 25);
    outline: none;
}

QHeaderView::section {
    background-color: #0F1A2D;
    color: #00E5FF;
    border: none;
    border-bottom: 1px solid rgba(0, 229, 255, 60);
    padding: 6px 10px;
    font-weight: 600;
}

/* Scrollbars */
QScrollBar:vertical {
    background: transparent;
    width: 8px;
    margin: 2px;
}
QScrollBar::handle:vertical {
    background: rgba(0, 229, 255, 70);
    border-radius: 4px;
    min-height: 24px;
}
QScrollBar::handle:vertical:hover {
    background: rgba(0, 229, 255, 130);
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}

/* Sliders & Checkboxes */
QSlider::groove:horizontal {
    height: 5px;
    background: #172338;
    border-radius: 2px;
}
QSlider::handle:horizontal {
    background: #00E5FF;
    width: 14px;
    height: 14px;
    margin: -5px 0;
    border-radius: 7px;
}
QCheckBox {
    spacing: 8px;
    color: #D0E0F5;
}
QCheckBox::indicator {
    width: 16px;
    height: 16px;
    border-radius: 4px;
    border: 1px solid rgba(0, 229, 255, 100);
    background: #0B1320;
}
QCheckBox::indicator:checked {
    background: #00E5FF;
    border: 1px solid #00E5FF;
}

/* Labels */
QLabel#SectionTitle {
    color: #00E5FF;
    font-size: 15px;
    font-weight: 700;
    letter-spacing: 0.8px;
}

QLabel#MutedLabel {
    color: #7E94B5;
    font-size: 12px;
}

QProgressBar {
    background-color: #0E1829;
    border: 1px solid rgba(0, 229, 255, 60);
    border-radius: 5px;
    text-align: center;
    color: #E2EEFF;
    height: 10px;
}
QProgressBar::chunk {
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #00E5FF, stop:1 #7C4DFF);
    border-radius: 4px;
}
"""
