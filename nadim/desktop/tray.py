"""
desktop/tray.py — System-tray presence for Project Nadim (Section 5.1).

PyQt6 tray icon showing connection status (laptop/phone/relay),
Digital Twin status, and quick controls (kill switch, push-to-talk mode,
open dashboard).
"""

from __future__ import annotations

import sys
import logging
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Optional, Callable

from PyQt6.QtWidgets import (
    QApplication,
    QSystemTrayIcon,
    QMenu,
    QMessageBox,
)
from PyQt6.QtGui import QIcon, QAction, QPixmap, QPainter, QColor, QFont
from PyQt6.QtCore import QTimer, Qt, pyqtSignal, QObject

logger = logging.getLogger(__name__)


# ── status enums ──────────────────────────────────────────────────────

class ConnectionState(Enum):
    CONNECTED = auto()
    DEGRADED = auto()
    DISCONNECTED = auto()


class TwinMode(Enum):
    """Digital Twin global mode."""
    T0_SILENT = "silent"
    T1_DRAFT = "draft"
    T2_AUTO = "auto"


# ── status dataclass ─────────────────────────────────────────────────

@dataclass
class NadimStatus:
    laptop: ConnectionState = ConnectionState.CONNECTED
    phone: ConnectionState = ConnectionState.DISCONNECTED
    relay: ConnectionState = ConnectionState.DISCONNECTED
    twin_mode: TwinMode = TwinMode.T1_DRAFT
    voice_active: bool = False
    pending_drafts: int = 0


# ── tray icon generator ─────────────────────────────────────────────

def _generate_icon(status: NadimStatus) -> QIcon:
    """Generate a dynamic tray icon reflecting current status."""
    size = 64
    pixmap = QPixmap(size, size)
    pixmap.fill(QColor(0, 0, 0, 0))
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)

    # Base circle colour based on worst connection
    states = [status.laptop, status.phone, status.relay]
    if all(s == ConnectionState.CONNECTED for s in states):
        base_colour = QColor(76, 175, 80)  # green
    elif any(s == ConnectionState.DISCONNECTED for s in states):
        base_colour = QColor(244, 67, 54)  # red
    else:
        base_colour = QColor(255, 193, 7)  # amber

    painter.setBrush(base_colour)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.drawEllipse(4, 4, size - 8, size - 8)

    # "N" letter
    painter.setPen(QColor(255, 255, 255))
    font = QFont("Segoe UI", 28, QFont.Weight.Bold)
    painter.setFont(font)
    painter.drawText(pixmap.rect(), Qt.AlignmentFlag.AlignCenter, "N")

    painter.end()
    return QIcon(pixmap)


# ── signals hub ──────────────────────────────────────────────────────

class TraySignals(QObject):
    """Signals emitted by the tray icon for other desktop modules."""
    open_dashboard = pyqtSignal()
    toggle_voice = pyqtSignal()
    kill_switch_activated = pyqtSignal()
    twin_mode_changed = pyqtSignal(str)  # TwinMode.value
    quit_requested = pyqtSignal()
    status_changed = pyqtSignal()


# ── tray controller ──────────────────────────────────────────────────

class NadimTray:
    """
    System-tray presence for Nadim.

    Usage::

        app = QApplication(sys.argv)
        tray = NadimTray()
        tray.show()
        sys.exit(app.exec())
    """

    ICON_REFRESH_MS = 5_000

    def __init__(
        self,
        status: Optional[NadimStatus] = None,
        on_dashboard: Optional[Callable[[], None]] = None,
        on_quit: Optional[Callable[[], None]] = None,
    ) -> None:
        self.status = status or NadimStatus()
        self.signals = TraySignals()
        self._on_dashboard = on_dashboard
        self._on_quit = on_quit

        # ── tray icon ────────────────────────────────────────────────
        self._tray = QSystemTrayIcon()
        self._tray.setIcon(_generate_icon(self.status))
        self._tray.setToolTip(self._tooltip())
        self._tray.activated.connect(self._on_activated)

        # ── context menu ─────────────────────────────────────────────
        self._menu = QMenu()
        self._build_menu()
        self._tray.setContextMenu(self._menu)

        # ── periodic icon refresh ────────────────────────────────────
        self._timer = QTimer()
        self._timer.timeout.connect(self.refresh)
        self._timer.start(self.ICON_REFRESH_MS)

    # ── menu construction ────────────────────────────────────────────

    def _build_menu(self) -> None:
        self._menu.clear()

        # Status header (non-clickable)
        header = QAction(self._status_line(), self._menu)
        header.setEnabled(False)
        self._menu.addAction(header)
        self._menu.addSeparator()

        # Dashboard
        dash_action = QAction("📊  Open Dashboard", self._menu)
        dash_action.triggered.connect(self._open_dashboard)
        self._menu.addAction(dash_action)

        # Voice toggle
        voice_label = "🎙  Stop Voice" if self.status.voice_active else "🎙  Start Voice"
        voice_action = QAction(voice_label, self._menu)
        voice_action.triggered.connect(lambda: self.signals.toggle_voice.emit())
        self._menu.addAction(voice_action)

        self._menu.addSeparator()

        # Digital Twin submenu
        twin_menu = self._menu.addMenu("🤖  Digital Twin")
        for mode in TwinMode:
            act = QAction(f"{'● ' if mode == self.status.twin_mode else '  '}{mode.value.title()}", twin_menu)
            act.triggered.connect(lambda checked, m=mode: self._set_twin_mode(m))
            twin_menu.addAction(act)

        # Kill switch
        kill_action = QAction("🛑  Kill Switch — Stop All Auto-Replies", self._menu)
        kill_action.triggered.connect(self._kill_switch)
        self._menu.addAction(kill_action)

        self._menu.addSeparator()

        # Quit
        quit_action = QAction("❌  Quit Nadim", self._menu)
        quit_action.triggered.connect(self._quit)
        self._menu.addAction(quit_action)

    # ── tooltip ──────────────────────────────────────────────────────

    def _tooltip(self) -> str:
        parts = [
            f"Nadim",
            f"Laptop: {self.status.laptop.name}",
            f"Phone:  {self.status.phone.name}",
            f"Relay:  {self.status.relay.name}",
            f"Twin:   {self.status.twin_mode.value}",
        ]
        if self.status.pending_drafts:
            parts.append(f"Drafts: {self.status.pending_drafts}")
        return "\n".join(parts)

    def _status_line(self) -> str:
        icons = {
            ConnectionState.CONNECTED: "🟢",
            ConnectionState.DEGRADED: "🟡",
            ConnectionState.DISCONNECTED: "🔴",
        }
        return (
            f"L{icons[self.status.laptop]} "
            f"P{icons[self.status.phone]} "
            f"R{icons[self.status.relay]} "
            f"| Twin: {self.status.twin_mode.value}"
        )

    # ── actions ──────────────────────────────────────────────────────

    def _on_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            self._open_dashboard()

    def _open_dashboard(self) -> None:
        logger.info("Opening dashboard")
        self.signals.open_dashboard.emit()
        if self._on_dashboard:
            self._on_dashboard()

    def _set_twin_mode(self, mode: TwinMode) -> None:
        logger.info("Digital Twin mode → %s", mode.value)
        self.status.twin_mode = mode
        self.signals.twin_mode_changed.emit(mode.value)
        self.refresh()

    def _kill_switch(self) -> None:
        """Section 4.4 — kill switch drops Digital Twin to T1 draft-only."""
        logger.warning("KILL SWITCH activated — Digital Twin → T1 draft")
        self.status.twin_mode = TwinMode.T1_DRAFT
        self.signals.kill_switch_activated.emit()
        self._tray.showMessage(
            "Nadim Kill Switch",
            "All auto-replies STOPPED. Digital Twin is now draft-only.",
            QSystemTrayIcon.MessageIcon.Warning,
            5000,
        )
        self.refresh()

    def _quit(self) -> None:
        logger.info("Quit requested from tray")
        self.signals.quit_requested.emit()
        if self._on_quit:
            self._on_quit()
        QApplication.quit()

    # ── public API ───────────────────────────────────────────────────

    def show(self) -> None:
        self._tray.show()
        logger.info("Tray icon visible")

    def hide(self) -> None:
        self._tray.hide()

    def refresh(self) -> None:
        """Re-render icon, tooltip, and menu to reflect current status."""
        self._tray.setIcon(_generate_icon(self.status))
        self._tray.setToolTip(self._tooltip())
        self._build_menu()
        self.signals.status_changed.emit()

    def update_connection(
        self,
        *,
        laptop: Optional[ConnectionState] = None,
        phone: Optional[ConnectionState] = None,
        relay: Optional[ConnectionState] = None,
    ) -> None:
        if laptop is not None:
            self.status.laptop = laptop
        if phone is not None:
            self.status.phone = phone
        if relay is not None:
            self.status.relay = relay
        self.refresh()

    def notify(self, title: str, message: str, *, critical: bool = False) -> None:
        icon = (
            QSystemTrayIcon.MessageIcon.Critical if critical
            else QSystemTrayIcon.MessageIcon.Information
        )
        self._tray.showMessage(title, message, icon, 8000 if critical else 4000)
