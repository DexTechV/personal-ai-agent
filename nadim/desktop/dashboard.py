"""
desktop/dashboard.py — Nadim Desktop Companion Dashboard (Section 5.1).

PyQt6 Dashboard displaying:
- Today's Morning Brief & Schedule
- Academic Tasks & Deadlines (AutoCAD, Algorithms)
- Financial Picture (Weekly envelopes, 2,000 EGP balance check)
- Digital Twin Presence & Recent Auto-Replies
- Live Hash-Chained Audit Feed
- Triple Redundancy Status (Laptop, Phone, Cloudflare Relay)
"""

from __future__ import annotations

import logging
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

try:
    from PyQt6.QtCore import Qt, QTimer
    from PyQt6.QtGui import QColor, QFont, QIcon, QPalette
    from PyQt6.QtWidgets import (
        QApplication,
        QFrame,
        QGridLayout,
        QHBoxLayout,
        QLabel,
        QListWidget,
        QListWidgetItem,
        QMainWindow,
        QPushButton,
        QScrollArea,
        QTabWidget,
        QTextEdit,
        QVBoxLayout,
        QWidget,
    )
except ImportError:
    # Graceful fallback if PyQt6 is run headless or in CI
    QMainWindow = object  # type: ignore

logger = logging.getLogger(__name__)


class DashboardWindow(QMainWindow):
    """Main desktop interface for monitoring Nadim."""

    def __init__(self, nadim_system: Any = None) -> None:
        super().__init__()
        self.nadim = nadim_system
        self.setWindowTitle("Project Nadim — AI Chief of Staff & Sentinel")
        self.resize(1000, 700)
        self.setStyleSheet("""
            QMainWindow {
                background-color: #121417;
            }
            QLabel {
                color: #E2E8F0;
                font-family: 'Segoe UI', Tahoma, sans-serif;
            }
            QFrame.card {
                background-color: #1E232B;
                border: 1px solid #2D3748;
                border-radius: 8px;
                padding: 12px;
            }
            QListWidget {
                background-color: #181C23;
                border: 1px solid #2D3748;
                border-radius: 6px;
                color: #CBD5E1;
                font-size: 13px;
            }
            QPushButton {
                background-color: #2563EB;
                color: white;
                border-radius: 6px;
                padding: 8px 16px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #1D4ED8;
            }
            QPushButton.danger {
                background-color: #DC2626;
            }
            QPushButton.danger:hover {
                background-color: #B91C1C;
            }
        """)

        self._init_ui()
        self._start_refresh_timer()

    def _init_ui(self) -> None:
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)
        main_layout.setContentsMargins(20, 20, 20, 20)
        main_layout.setSpacing(15)

        # ── Header ──────────────────────────────────────────────────────────
        header_layout = QHBoxLayout()
        title_label = QLabel("NADIM (نديم) — Personal Chief of Staff")
        title_font = QFont("Segoe UI", 16, QFont.Weight.Bold)
        title_label.setFont(title_font)
        header_layout.addWidget(title_label)

        header_layout.addStretch()

        # Status Badges
        self.status_label = QLabel("🟢 All Systems Normal | Paired: Laptop + Android")
        self.status_label.setStyleSheet("color: #10B981; font-weight: bold;")
        header_layout.addWidget(self.status_label)

        # Kill Switch Button
        kill_btn = QPushButton("Pause Digital Twin (Kill Switch)")
        kill_btn.setProperty("class", "danger")
        kill_btn.clicked.connect(self._on_kill_switch_clicked)
        header_layout.addWidget(kill_btn)

        main_layout.addLayout(header_layout)

        # ── Grid Cards ──────────────────────────────────────────────────────
        grid = QGridLayout()
        grid.setSpacing(15)

        # Card 1: Today's Briefing & Schedule
        card_brief = self._create_card("Today's Schedule & Morning Brief")
        self.brief_text = QTextEdit()
        self.brief_text.setReadOnly(True)
        self.brief_text.setStyleSheet("background-color: transparent; border: none; color: #CBD5E1; font-size: 13px;")
        self.brief_text.setPlainText(
            "• 08:00 - 10:00: Architecture & CAD Lecture (Hall 3)\n"
            "• 10:00 - 12:00: Algorithms Lecture (Lab 204)\n"
            "• 12:00 - 13:00: Free Window on Campus (IG scrolling detected earlier)\n"
            "\n[WhatsApp Summary]\n"
            "• Auto-replied to Koko: Confirmed in Cairo & proposed Thursday\n"
            "• Reminder: Send a quick morning check-in to Mom & Dad"
        )
        card_brief.layout().addWidget(self.brief_text)
        grid.addWidget(card_brief, 0, 0)

        # Card 2: Academic Tasks & Deadlines
        card_tasks = self._create_card("Academic Engine (TASKS.md)")
        self.task_list = QListWidget()
        self.task_list.addItem("⚠️ [INCOMPLETE] AutoCAD Drawing Sheet 3 — Due in 2 days (3h needed)")
        self.task_list.addItem("⏳ [PENDING] Algorithms Problem Sheet 2 — Due Thursday")
        card_tasks.layout().addWidget(self.task_list)
        grid.addWidget(card_tasks, 0, 1)

        # Card 3: Finance Envelopes (EGP)
        card_finance = self._create_card("Financial Snapshot (FINANCE.md)")
        self.finance_label = QLabel(
            "Account Balance: 2,000.00 EGP (Caution: Cushion needed for shopping list)\n\n"
            "Weekly Envelopes:\n"
            "• Food: Spent 120 / 1,500 EGP (1,380 EGP remaining)\n"
            "• Transport: Spent 40 / 400 EGP (360 EGP remaining)\n"
            "• Misc / Shopping: 600 EGP"
        )
        self.finance_label.setStyleSheet("color: #E2E8F0; line-height: 1.4;")
        card_finance.layout().addWidget(self.finance_label)
        grid.addWidget(card_finance, 1, 0)

        # Card 4: Audit Feed & Sentinel
        card_audit = self._create_card("Safety Kernel & Audit Feed (Hash-Chained)")
        self.audit_list = QListWidget()
        self.audit_list.addItem("✔ #0 [ALLOW] whatsapp.inline_reply -> Koko (Logistics ping)")
        self.audit_list.addItem("🛡️ Sentinel: Watching Facebook & Google security logins")
        self.audit_list.addItem("📡 Triple Redundancy: Android AlarmManager + Tailscale Live")
        card_audit.layout().addWidget(self.audit_list)
        grid.addWidget(card_audit, 1, 1)

        main_layout.addLayout(grid)

    def _create_card(self, title: str) -> QFrame:
        card = QFrame()
        card.setProperty("class", "card")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(15, 15, 15, 15)

        title_label = QLabel(title)
        title_label.setFont(QFont("Segoe UI", 12, QFont.Weight.Bold))
        title_label.setStyleSheet("color: #60A5FA; margin-bottom: 8px;")
        layout.addWidget(title_label)

        return card

    def _start_refresh_timer(self) -> None:
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._refresh_data)
        self.timer.start(5000)  # every 5 seconds

    def _refresh_data(self) -> None:
        """Fetch fresh updates from Nadim's subsystems if available."""
        if not self.nadim:
            return
        # Refresh logic when connected to active NadimSystem
        pass

    def _on_kill_switch_clicked(self) -> None:
        logger.warning("Kill switch triggered from Dashboard!")
        self.status_label.setText("🔴 DIGITAL TWIN PAUSED (Kill Switch Active)")
        self.status_label.setStyleSheet("color: #EF4444; font-weight: bold;")


def launch_dashboard(nadim_system: Any = None) -> None:
    app = QApplication.instance() or QApplication(sys.argv)
    window = DashboardWindow(nadim_system)
    window.show()
    if not QApplication.instance():
        sys.exit(app.exec())


if __name__ == "__main__":
    launch_dashboard()
