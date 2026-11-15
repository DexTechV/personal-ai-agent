"""
core/tools/tasks.py — Academic Engine & Assignment Tracker (Section 11).

Tracks Daniel's university assignments (AutoCAD, Algorithms, Sheets, etc.),
schedules work blocks >= 2 days before deadlines, and flags unfinished tasks
in the morning brief.
"""

from __future__ import annotations

import logging
import re
import sqlite3
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


@dataclass
class AcademicTask:
    id: str
    title: str
    course: str
    deadline: str
    status: str  # "not_started", "incomplete", "completed"
    estimated_hours: float
    source: str
    confidence: float
    notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "course": self.course,
            "deadline": self.deadline,
            "status": self.status,
            "estimated_hours": self.estimated_hours,
            "source": self.source,
            "confidence": self.confidence,
            "notes": self.notes,
        }


class AcademicEngine:
    """Manages course assignments, sheets, and study block scheduling."""

    def __init__(self, db_path: Path | str) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._get_connection() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS academic_tasks (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    course TEXT NOT NULL,
                    deadline TEXT NOT NULL,
                    status TEXT NOT NULL,
                    estimated_hours REAL NOT NULL,
                    source TEXT NOT NULL,
                    confidence REAL NOT NULL,
                    notes TEXT
                )
            """)
            # Preload Daniel's typical assignments if empty
            count = conn.execute("SELECT count(*) as c FROM academic_tasks").fetchone()["c"]
            if count == 0:
                conn.execute(
                    """
                    INSERT INTO academic_tasks (id, title, course, deadline, status, estimated_hours, source, confidence, notes)
                    VALUES
                    ('task_autocad_01', 'AutoCAD Drawing Sheet 3', 'Computer Aided Design', '2026-11-17T23:59:00', 'incomplete', 3.0, 'syllabus', 1.0, 'Needs dimensions and title block filled'),
                    ('task_algo_01', 'Algorithms Problem Sheet 2', 'Algorithms', '2026-11-19T23:59:00', 'not_started', 2.5, 'study_group', 0.95, 'Due Thursday')
                    """
                )
            conn.commit()

    def get_pending_tasks(self) -> List[AcademicTask]:
        """Fetch all tasks that are incomplete or not started."""
        with self._get_connection() as conn:
            rows = conn.execute(
                "SELECT * FROM academic_tasks WHERE status != 'completed' ORDER BY deadline ASC"
            ).fetchall()
            return [
                AcademicTask(
                    id=r["id"],
                    title=r["title"],
                    course=r["course"],
                    deadline=r["deadline"],
                    status=r["status"],
                    estimated_hours=r["estimated_hours"],
                    source=r["source"],
                    confidence=r["confidence"],
                    notes=r["notes"] or "",
                )
                for r in rows
            ]

    def update_task_status(self, task_id: str, new_status: str, notes: Optional[str] = None) -> bool:
        """Update assignment status (e.g. marked incomplete or completed)."""
        with self._get_connection() as conn:
            if notes is not None:
                cur = conn.execute(
                    "UPDATE academic_tasks SET status = ?, notes = ? WHERE id = ?",
                    (new_status, notes, task_id),
                )
            else:
                cur = conn.execute(
                    "UPDATE academic_tasks SET status = ? WHERE id = ?",
                    (new_status, task_id),
                )
            conn.commit()
            return cur.rowcount > 0

    def parse_incoming_message_for_tasks(self, sender: str, text: str) -> Optional[AcademicTask]:
        """
        Detect assignment signals in group chats or DMs.
        Looks for keywords: شيت, تسليم, assignment, deadline, quiz, مشروع.
        """
        text_lower = text.lower()
        keywords = ["شيت", "تسليم", "assignment", "due", "quiz", "مشروع", "autocad", "sheet"]
        if not any(k in text_lower for k in keywords):
            return None

        # Regex for date hints e.g. "Thursday", "الخميس", "بكرة"
        deadline = (datetime.now() + timedelta(days=3)).strftime("%Y-%m-%d") + "T23:59:00"

        # Course inference
        course = "General"
        if "autocad" in text_lower or "كاد" in text_lower or "رسم" in text_lower:
            course = "Computer Aided Design"
        elif "algo" in text_lower or "خوارزميات" in text_lower:
            course = "Algorithms"

        task = AcademicTask(
            id=str(uuid.uuid4())[:8],
            title=f"Detected: {text[:40]}...",
            course=course,
            deadline=deadline,
            status="not_started",
            estimated_hours=2.0,
            source=f"chat:{sender}",
            confidence=0.88,
            notes=text,
        )

        with self._get_connection() as conn:
            conn.execute(
                """
                INSERT INTO academic_tasks (id, title, course, deadline, status, estimated_hours, source, confidence, notes)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    task.id,
                    task.title,
                    task.course,
                    task.deadline,
                    task.status,
                    task.estimated_hours,
                    task.source,
                    task.confidence,
                    task.notes,
                ),
            )
            conn.commit()
        return task
