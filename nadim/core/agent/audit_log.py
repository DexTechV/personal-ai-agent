"""
core/agent/audit_log.py — Hash-chained append-only audit log (Sections 4.2, 14).

All T2/T3 actions, policy decisions, and digital twin auto-replies must be
recorded in an append-only JSONL file where each record references the SHA-256
hash of the previous record.
Audit writes happen BEFORE tool execution to ensure fail-closed safety.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

logger = logging.getLogger(__name__)

GENESIS_HASH = "0000000000000000000000000000000000000000000000000000000000000000"


class AuditRecord:
    def __init__(
        self,
        index: int,
        timestamp: str,
        prev_hash: str,
        record_type: str,
        action: str,
        actor: str,
        payload: dict[str, Any],
        decision: str,
        reason: str,
        record_hash: Optional[str] = None,
    ) -> None:
        self.index = index
        self.timestamp = timestamp
        self.prev_hash = prev_hash
        self.record_type = record_type
        self.action = action
        self.actor = actor
        self.payload = payload
        self.decision = decision
        self.reason = reason
        self.record_hash = record_hash or self.compute_hash()

    def compute_hash(self) -> str:
        data_to_hash = {
            "index": self.index,
            "timestamp": self.timestamp,
            "prev_hash": self.prev_hash,
            "record_type": self.record_type,
            "action": self.action,
            "actor": self.actor,
            "payload": self.payload,
            "decision": self.decision,
            "reason": self.reason,
        }
        serialized = json.dumps(data_to_hash, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(serialized.encode("utf-8")).hexdigest()

    def to_dict(self) -> dict[str, Any]:
        return {
            "index": self.index,
            "timestamp": self.timestamp,
            "prev_hash": self.prev_hash,
            "record_type": self.record_type,
            "action": self.action,
            "actor": self.actor,
            "payload": self.payload,
            "decision": self.decision,
            "reason": self.reason,
            "hash": self.record_hash,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AuditRecord:
        return cls(
            index=data["index"],
            timestamp=data["timestamp"],
            prev_hash=data["prev_hash"],
            record_type=data["record_type"],
            action=data["action"],
            actor=data["actor"],
            payload=data["payload"],
            decision=data["decision"],
            reason=data["reason"],
            record_hash=data["hash"],
        )


class AuditLog:
    """Thread-safe append-only hash-chained audit logger."""

    def __init__(self, log_path: Path | str) -> None:
        self.log_path = Path(log_path)
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._last_hash = GENESIS_HASH
        self._next_index = 0
        self._initialize_chain()

    def _initialize_chain(self) -> None:
        """Scan existing records to verify chain and find the last hash."""
        if not self.log_path.exists():
            return

        with open(self.log_path, "r", encoding="utf-8") as f:
            last_record = None
            for line in f:
                line = line.strip()
                if not line:
                    continue
                data = json.loads(line)
                record = AuditRecord.from_dict(data)
                last_record = record

            if last_record:
                self._last_hash = last_record.record_hash
                self._next_index = last_record.index + 1

    def append(
        self,
        record_type: str,
        action: str,
        actor: str,
        payload: dict[str, Any],
        decision: str,
        reason: str = "",
    ) -> AuditRecord:
        """
        Append a new hash-chained entry to the log.
        This must be called before any T2/T3 action is executed.
        """
        with self._lock:
            now_iso = datetime.now(timezone.utc).isoformat()
            record = AuditRecord(
                index=self._next_index,
                timestamp=now_iso,
                prev_hash=self._last_hash,
                record_type=record_type,
                action=action,
                actor=actor,
                payload=payload,
                decision=decision,
                reason=reason,
            )

            # Write to disk with fsync for durability
            with open(self.log_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(record.to_dict(), ensure_ascii=False) + "\n")
                f.flush()
                os.fsync(f.fileno())

            self._last_hash = record.record_hash
            self._next_index += 1
            logger.info("Audit entry #%d logged: %s [%s]", record.index, action, decision)
            return record

    def verify_integrity(self) -> tuple[bool, Optional[str]]:
        """
        Validate the complete hash chain from start to finish.
        Returns (is_valid, error_message).
        """
        with self._lock:
            if not self.log_path.exists():
                return True, None

            expected_prev_hash = GENESIS_HASH
            with open(self.log_path, "r", encoding="utf-8") as f:
                for idx, line in enumerate(f):
                    line = line.strip()
                    if not line:
                        continue
                    data = json.loads(line)
                    record = AuditRecord.from_dict(data)

                    if record.index != idx:
                        return False, f"Broken index sequence at line {idx}: expected {idx}, got {record.index}"

                    if record.prev_hash != expected_prev_hash:
                        return False, (
                            f"Broken hash chain at line {idx}: "
                            f"expected prev_hash {expected_prev_hash}, got {record.prev_hash}"
                        )

                    computed = record.compute_hash()
                    if record.record_hash != computed:
                        return False, (
                            f"Tampered record at line {idx}: "
                            f"stored {record.record_hash}, computed {computed}"
                        )

                    expected_prev_hash = record.record_hash

            return True, None
