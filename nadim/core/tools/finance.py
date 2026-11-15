"""
core/tools/finance.py — Finance Tracker & Egyptian Bank SMS Parser (Sections 6.2, 12).

Features:
1. Rule-based regex parser FIRST for Egyptian banks/wallets:
   - CIB (Commercial International Bank)
   - NBE (National Bank of Egypt)
   - Vodafone Cash
   - InstaPay
   - Fawry
   - Etisalat Cash
2. SQLite ledger for transactions & weekly budget envelopes.
3. Conversational voice logging ("صرفت 120 جنيه أكل و 40 مواصلات").
4. Alerts on debits >= 1000 EGP and low remaining balance warnings (e.g. 2000 EGP remaining).
5. Strictly FAIL-CLOSED: Nadim never touches, moves, or transfers money. Logging only.
"""

from __future__ import annotations

import logging
import re
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)


class Transaction:
    def __init__(
        self,
        tx_id: str,
        bank: str,
        merchant: str,
        amount_egp: float,
        tx_type: str,  # debit, credit, transfer
        category: str,
        balance_after: Optional[float],
        timestamp: str,
        raw_sms: str = "",
        confidence: float = 1.0,
    ) -> None:
        self.tx_id = tx_id
        self.bank = bank
        self.merchant = merchant
        self.amount_egp = amount_egp
        self.tx_type = tx_type
        self.category = category
        self.balance_after = balance_after
        self.timestamp = timestamp
        self.raw_sms = raw_sms
        self.confidence = confidence

    def to_dict(self) -> dict[str, Any]:
        return {
            "tx_id": self.tx_id,
            "bank": self.bank,
            "merchant": self.merchant,
            "amount_egp": self.amount_egp,
            "tx_type": self.tx_type,
            "category": self.category,
            "balance_after": self.balance_after,
            "timestamp": self.timestamp,
            "confidence": self.confidence,
        }


class BankSMSParser:
    """Deterministic regex parser for Egyptian financial SMS notifications."""

    # Patterns matching Egyptian banking and e-wallet formats
    PATTERNS = {
        "vodafone_cash": [
            # تم تحويل مبلغ 150.00 جنيه إلى 010xxxxxxxx. مصاريف الخدمة 1.00 جنيه. رصيدك الحالي 2000.50 جنيه.
            re.compile(r"تم\s+(?:تحويل|خصم|دفع)\s+مبلغ\s+([\d\.,]+)\s+جنيه.*رصيدك\s+الحالي\s+([\d\.,]+)", re.IGNORECASE),
            re.compile(r"تم\s+(?:تحويل|خصم|دفع)\s+مبلغ\s+([\d\.,]+)\s+جنيه", re.IGNORECASE),
            # تم استلام مبلغ 500.00 جنيه من ...
            re.compile(r"تم\s+استلام\s+مبلغ\s+([\d\.,]+)\s+جنيه.*رصيدك\s+الحالي\s+([\d\.,]+)", re.IGNORECASE),
            re.compile(r"تم\s+استلام\s+مبلغ\s+([\d\.,]+)\s+جنيه", re.IGNORECASE),
        ],
        "instapay": [
            # Transferred EGP 450.00 to ... Available balance EGP 1550.00
            re.compile(r"(?:Transferred|Sent|Paid)\s+EGP\s*([\d\.,]+).*balance\s+(?:is\s+)?EGP\s*([\d\.,]+)", re.IGNORECASE),
            re.compile(r"(?:Transferred|Sent|Paid)\s+EGP\s*([\d\.,]+)", re.IGNORECASE),
            # Received EGP 1,200.00 from ...
            re.compile(r"Received\s+EGP\s*([\d\.,]+).*balance\s+(?:is\s+)?EGP\s*([\d\.,]+)", re.IGNORECASE),
            re.compile(r"Received\s+EGP\s*([\d\.,]+)", re.IGNORECASE),
            # تم تحويل ... عبر انستاباي
            re.compile(r"تم\s+تحويل\s+([\d\.,]+)\s*(?:جم|جنيه).*?انستاباي", re.IGNORECASE),
        ],
        "cib": [
            # Purchase of EGP 340.50 at CARREFOUR with card ending ... Available balance: EGP 2100.00
            re.compile(r"Purchase\s+of\s+EGP\s*([\d\.,]+)\s+at\s+([A-Za-z0-9\s\-]+?)\s+with\s+card.*?(?:Available\s+balance:?\s*EGP\s*([\d\.,]+))?", re.IGNORECASE),
            # Debited by EGP 500.00 ...
            re.compile(r"Debited\s+by\s+EGP\s*([\d\.,]+).*?(?:Balance:?\s*EGP\s*([\d\.,]+))?", re.IGNORECASE),
        ],
        "nbe": [
            # NBE: تم خصم مبلغ 250.00 جم بحسابكم ... رصيدكم الحالي 4500.00 جم
            re.compile(r"تم\s+خصم\s+مبلغ\s+([\d\.,]+)\s*جم.*?(?:رصيدكم\s+الحالي\s+([\d\.,]+))?", re.IGNORECASE),
            # NBE: عملية شراء بمبلغ 120.00 جم لدى ...
            re.compile(r"عملية\s+شراء\s+بمبلغ\s+([\d\.,]+)\s*جم\s+لدى\s+(.*?)(?:\.|$)", re.IGNORECASE),
        ],
        "fawry": [
            # فوري: تم سداد مبلغ 85.00 جنيه لخدمة ...
            re.compile(r"تم\s+(?:سداد|شحن|دفع)\s+مبلغ\s+([\d\.,]+)\s+جنيه\s+لخدمة\s+(.*?)(?:\.|$)", re.IGNORECASE),
        ],
        "etisalat_cash": [
            # اتصالات كاش: تم خصم 200 جنيه ... رصيدك الحالي 1200 جنيه
            re.compile(r"تم\s+(?:خصم|تحويل)\s+([\d\.,]+)\s+جنيه.*?(?:رصيدك\s+الحالي\s+([\d\.,]+))?", re.IGNORECASE),
        ],
    }

    @classmethod
    def parse_sms(cls, sender: str, text: str) -> Optional[Transaction]:
        sender_lower = sender.lower()
        now_iso = datetime.now(timezone.utc).isoformat()

        # Identify bank
        bank_key = None
        if "vodafone" in sender_lower or "vf-cash" in sender_lower:
            bank_key = "vodafone_cash"
        elif "instapay" in sender_lower:
            bank_key = "instapay"
        elif "cib" in sender_lower:
            bank_key = "cib"
        elif "nbe" in sender_lower or "ahli" in sender_lower:
            bank_key = "nbe"
        elif "fawry" in sender_lower:
            bank_key = "fawry"
        elif "etisalat" in sender_lower or "e&" in sender_lower:
            bank_key = "etisalat_cash"

        if not bank_key:
            # Fallback search across all patterns
            for key in cls.PATTERNS:
                if key.replace("_", "") in sender_lower:
                    bank_key = key
                    break

        if not bank_key:
            return None

        patterns = cls.PATTERNS.get(bank_key, [])
        for p in patterns:
            match = p.search(text)
            if match:
                groups = match.groups()
                amount_str = groups[0].replace(",", "")
                try:
                    amount = float(amount_str)
                except ValueError:
                    continue

                merchant = "Unknown"
                balance: Optional[float] = None

                if len(groups) > 1 and groups[1]:
                    try:
                        balance = float(groups[1].replace(",", ""))
                    except ValueError:
                        merchant = groups[1].strip()

                if len(groups) > 2 and groups[2]:
                    try:
                        balance = float(groups[2].replace(",", ""))
                    except ValueError:
                        pass

                # Detect type
                tx_type = "debit"
                if "استلام" in text or "Received" in text or "إيداع" in text:
                    tx_type = "credit"

                return Transaction(
                    tx_id=str(uuid.uuid4()),
                    bank=bank_key.upper().replace("_", " "),
                    merchant=merchant,
                    amount_egp=amount,
                    tx_type=tx_type,
                    category=cls._categorize_merchant(merchant),
                    balance_after=balance,
                    timestamp=now_iso,
                    raw_sms=text,
                    confidence=0.98,
                )
        return None

    @staticmethod
    def _categorize_merchant(merchant: str) -> str:
        m = merchant.lower()
        if any(w in m for w in ["uber", "careem", "metro", "bus", "transport", "مواصلات"]):
            return "transport"
        if any(w in m for w in ["food", "kfc", "mcdonald", "supermarket", "carrefour", "spinneys", "أكل", "مطعم"]):
            return "food"
        return "misc"


class FinanceLedger:
    """Manages Daniel's financial ledger, balances, and weekly budget envelopes."""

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
                CREATE TABLE IF NOT EXISTS transactions (
                    tx_id TEXT PRIMARY KEY,
                    bank TEXT,
                    merchant TEXT,
                    amount_egp REAL,
                    tx_type TEXT,
                    category TEXT,
                    balance_after REAL,
                    timestamp TEXT,
                    raw_sms TEXT,
                    confidence REAL
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS envelopes (
                    category TEXT PRIMARY KEY,
                    weekly_budget REAL,
                    spent REAL DEFAULT 0.0
                )
            """)
            # Initialize default envelopes
            conn.execute("INSERT OR IGNORE INTO envelopes (category, weekly_budget, spent) VALUES ('food', 1500.0, 0.0)")
            conn.execute("INSERT OR IGNORE INTO envelopes (category, weekly_budget, spent) VALUES ('transport', 400.0, 0.0)")
            conn.execute("INSERT OR IGNORE INTO envelopes (category, weekly_budget, spent) VALUES ('misc', 600.0, 0.0)")
            conn.commit()

    def record_transaction(self, tx: Transaction) -> Tuple[bool, Optional[str]]:
        """
        Record transaction and update budget envelopes.
        Returns (needs_alert, alert_reason).
        """
        with self._get_connection() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO transactions
                (tx_id, bank, merchant, amount_egp, tx_type, category, balance_after, timestamp, raw_sms, confidence)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    tx.tx_id,
                    tx.bank,
                    tx.merchant,
                    tx.amount_egp,
                    tx.tx_type,
                    tx.category,
                    tx.balance_after,
                    tx.timestamp,
                    tx.raw_sms,
                    tx.confidence,
                ),
            )
            # Update envelope if debit
            if tx.tx_type == "debit":
                conn.execute(
                    "UPDATE envelopes SET spent = spent + ? WHERE category = ?",
                    (tx.amount_egp, tx.category),
                )
            conn.commit()

        # Standing alert check
        needs_alert = False
        alert_reason = None

        if tx.amount_egp >= 1000.0 and tx.tx_type == "debit":
            needs_alert = True
            alert_reason = f"Large debit detected: {tx.amount_egp:.1f} EGP from {tx.bank} ({tx.merchant})"

        if tx.balance_after is not None and tx.balance_after <= 2000.0:
            needs_alert = True
            alert_reason = f"Account balance is low: {tx.balance_after:.1f} EGP left in {tx.bank}."

        return needs_alert, alert_reason

    def parse_voice_log(self, text: str) -> List[Transaction]:
        """
        Conversational voice expense logger:
        e.g. 'صرفت 120 جنيه أكل و 40 مواصلات'
        """
        now_iso = datetime.now(timezone.utc).isoformat()
        results: List[Transaction] = []

        # Find patterns like <amount> جنيه <category> or <amount> <category>
        food_match = re.search(r"(\d+(?:\.\d+)?)\s*(?:جنيه)?\s*(?:أكل|طعام|food)", text)
        if food_match:
            results.append(
                Transaction(
                    tx_id=str(uuid.uuid4()),
                    bank="CASH",
                    merchant="Food",
                    amount_egp=float(food_match.group(1)),
                    tx_type="debit",
                    category="food",
                    balance_after=None,
                    timestamp=now_iso,
                    raw_sms=text,
                    confidence=0.95,
                )
            )

        transport_match = re.search(r"(\d+(?:\.\d+)?)\s*(?:جنيه)?\s*(?:مواصلات|اوبر|transport)", text)
        if transport_match:
            results.append(
                Transaction(
                    tx_id=str(uuid.uuid4()),
                    bank="CASH",
                    merchant="Transport",
                    amount_egp=float(transport_match.group(1)),
                    tx_type="debit",
                    category="transport",
                    balance_after=None,
                    timestamp=now_iso,
                    raw_sms=text,
                    confidence=0.95,
                )
            )

        for tx in results:
            self.record_transaction(tx)

        return results

    def get_weekly_summary(self) -> dict[str, Any]:
        """Summary of envelopes and recent expenses."""
        with self._get_connection() as conn:
            envelopes = conn.execute("SELECT * FROM envelopes").fetchall()
            latest_tx = conn.execute(
                "SELECT * FROM transactions ORDER BY timestamp DESC LIMIT 5"
            ).fetchall()

            env_data = {
                r["category"]: {
                    "budget": r["weekly_budget"],
                    "spent": r["spent"],
                    "remaining": max(0.0, r["weekly_budget"] - r["spent"]),
                }
                for r in envelopes
            }
            return {
                "envelopes": env_data,
                "recent_count": len(latest_tx),
                "latest_balance": latest_tx[0]["balance_after"] if (latest_tx and latest_tx[0]["balance_after"]) else None,
            }
