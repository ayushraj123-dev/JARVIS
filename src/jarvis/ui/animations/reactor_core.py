"""Custom-painted futuristic J.A.R.V.I.S. AI Reactor Core widget."""

from __future__ import annotations

import math
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QRadialGradient
from PySide6.QtWidgets import QWidget

from jarvis.core.constants import AssistantState


class JarvisCoreWidget(QWidget):
    """Animated futuristic AI orb/reactor reflecting live assistant states."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumSize(260, 260)
        self._state: AssistantState = AssistantState.IDLE
        self._status_detail: str = "System Ready"
        self._phase: float = 0.0
        self._audio_level: float = 0.0
        self._animations_enabled: bool = True

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(33)  # ~30 FPS for smooth, low-CPU rendering

    def set_state(self, state: AssistantState | str, detail: str = "") -> None:
        if isinstance(state, str):
            try:
                state = AssistantState(state)
            except ValueError:
                state = AssistantState.IDLE
        self._state = state
        self._status_detail = detail or state.value
        self.update()

    def set_audio_level(self, level: float) -> None:
        """Update normalized audio level (0.0 to 1.0) for reactive waveforms."""
        self._audio_level = max(0.0, min(1.0, float(level)))

    def set_animations_enabled(self, enabled: bool, fps: int = 30) -> None:
        self._animations_enabled = enabled
        interval_ms = max(16, int(1000 / max(15, fps)))
        if enabled:
            self._timer.start(interval_ms)
        else:
            self._timer.stop()
            self.update()

    def _tick(self) -> None:
        speed = {
            AssistantState.IDLE: 0.04,
            AssistantState.LISTENING: 0.11,
            AssistantState.PROCESSING: 0.16,
            AssistantState.SPEAKING: 0.13,
            AssistantState.ERROR: 0.09,
        }.get(self._state, 0.04)
        self._phase = (self._phase + speed) % (2.0 * math.pi * 100.0)
        self.update()

    def _palette_for_state(self) -> tuple[QColor, QColor]:
        if self._state == AssistantState.ERROR:
            return QColor(255, 75, 92), QColor(255, 145, 0)
        if self._state == AssistantState.PROCESSING:
            return QColor(124, 77, 255), QColor(0, 229, 255)
        if self._state == AssistantState.LISTENING:
            return QColor(0, 240, 255), QColor(41, 121, 255)
        if self._state == AssistantState.SPEAKING:
            return QColor(0, 229, 255), QColor(156, 100, 255)
        return QColor(0, 200, 235), QColor(41, 121, 255)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        w, h = self.width(), self.height()
        cx, cy = w / 2.0, h / 2.0
        base_r = min(w, h) * 0.36

        primary, secondary = self._palette_for_state()
        breath = math.sin(self._phase) * 0.5 + 0.5
        amp = self._audio_level

        # Outer ambient glow
        glow_r = base_r * (1.28 + 0.08 * breath + 0.18 * amp)
        glow = QRadialGradient(cx, cy, glow_r)
        glow_c = QColor(primary)
        glow_c.setAlpha(65 if self._state == AssistantState.IDLE else 110)
        glow.setColorAt(0.0, glow_c)
        glow.setColorAt(0.65, QColor(secondary.red(), secondary.green(), secondary.blue(), 28))
        glow.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.setBrush(glow)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(QPointF(cx, cy), glow_r, glow_r)

        # Outer segmented telemetry ring
        outer_r = base_r * 1.04
        outer_rect = QRectF(cx - outer_r, cy - outer_r, outer_r * 2, outer_r * 2)
        rot_deg = math.degrees(self._phase * 0.8) % 360.0
        pen_outer = QPen(QColor(primary.red(), primary.green(), primary.blue(), 170), 2.2)
        painter.setPen(pen_outer)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for idx in range(4):
            start_angle = int((rot_deg + idx * 90) * 16)
            painter.drawArc(outer_rect, start_angle, 58 * 16)

        # Counter-rotating inner technical ring
        mid_r = base_r * 0.84
        mid_rect = QRectF(cx - mid_r, cy - mid_r, mid_r * 2, mid_r * 2)
        rot_mid = -math.degrees(self._phase * 1.3) % 360.0
        pen_mid = QPen(QColor(secondary.red(), secondary.green(), secondary.blue(), 190), 2.0)
        painter.setPen(pen_mid)
        for idx in range(6):
            start_angle = int((rot_mid + idx * 60) * 16)
            painter.drawArc(mid_rect, start_angle, 34 * 16)

        # Orbiting energy particles during PROCESSING
        if self._state == AssistantState.PROCESSING:
            painter.setPen(Qt.PenStyle.NoPen)
            for p_idx in range(8):
                ang = self._phase * 1.8 + p_idx * (math.pi / 4.0)
                pr = base_r * (0.94 + 0.05 * math.sin(self._phase * 2 + p_idx))
                px = cx + math.cos(ang) * pr
                py = cy + math.sin(ang) * pr
                painter.setBrush(primary if p_idx % 2 == 0 else secondary)
                painter.drawEllipse(QPointF(px, py), 3.2, 3.2)

        # Circular harmonic waveform during LISTENING or SPEAKING
        if self._state in (AssistantState.LISTENING, AssistantState.SPEAKING):
            bars = 48
            wave_r = base_r * 0.68
            painter.setPen(QPen(primary, 2.0))
            for i in range(bars):
                angle = (2.0 * math.pi * i) / bars
                harmonic = abs(math.sin(self._phase * 2.5 + i * 0.45))
                boost = amp * 20.0 if self._state == AssistantState.LISTENING else 12.0 * harmonic
                bar_len = 4.0 + boost * (0.4 + 0.6 * harmonic)
                x1 = cx + math.cos(angle) * wave_r
                y1 = cy + math.sin(angle) * wave_r
                x2 = cx + math.cos(angle) * (wave_r + bar_len)
                y2 = cy + math.sin(angle) * (wave_r + bar_len)
                painter.drawLine(QPointF(x1, y1), QPointF(x2, y2))

        # Central core sphere
        core_r = base_r * (0.48 + 0.04 * breath + 0.06 * amp)
        core_grad = QRadialGradient(cx, cy, core_r)
        core_grad.setColorAt(0.0, QColor(235, 252, 255, 240))
        core_grad.setColorAt(0.45, primary)
        core_grad.setColorAt(1.0, QColor(secondary.red(), secondary.green(), secondary.blue(), 190))
        painter.setBrush(core_grad)
        painter.setPen(QPen(QColor(255, 255, 255, 160), 1.4))
        painter.drawEllipse(QPointF(cx, cy), core_r, core_r)

        # State label inside/below core
        painter.setPen(QColor(226, 238, 255))
        font = QFont("Segoe UI Variable", 10, QFont.Weight.Bold)
        font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 2.0)
        painter.setFont(font)
        state_rect = QRectF(0, cy + base_r * 1.12, w, 22)
        painter.drawText(state_rect, Qt.AlignmentFlag.AlignCenter, self._state.value)

        detail_font = QFont("Segoe UI", 9)
        painter.setFont(detail_font)
        painter.setPen(QColor(145, 170, 204))
        detail_rect = QRectF(12, cy + base_r * 1.12 + 20, w - 24, 20)
        painter.drawText(detail_rect, Qt.AlignmentFlag.AlignCenter, self._status_detail)
