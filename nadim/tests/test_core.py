"""
tests/test_core.py — Unit and guard tests for Project Nadim.
"""

import tempfile
import unittest
from pathlib import Path

from core.agent.audit_log import AuditLog
from core.agent.policy_engine import PolicyEngine
from core.models.events import PolicyDecision, ToolProposal, ToolTier
from core.tools.finance import BankSMSParser, FinanceLedger
from core.context.engine import ContextEngine
from core.twin.category_router import CategoryRouter, MessageCategory


class TestProjectNadimCore(unittest.TestCase):

    def test_audit_log_hash_chain(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            log_file = Path(tmpdir) / "audit.jsonl"
            audit = AuditLog(log_file)
            audit.append("test_type", "action1", "daniels_phone", {"param": 1}, "ALLOW")
            audit.append("test_type", "action2", "daniels_laptop", {"param": 2}, "ALLOW")

            valid, err = audit.verify_integrity()
            self.assertTrue(valid)
            self.assertIsNone(err)

    def test_policy_engine_fail_closed_unauthorized_device(self):
        engine = PolicyEngine(allowed_devices={"daniels_phone"})
        proposal = ToolProposal(
            tool="whatsapp.send",
            tier=ToolTier.T2_SEND_ACT,
            origin_device_id="unauthorized_hacker_device",
            args={"to": "someone", "message": "hello"},
        )
        result = engine.evaluate(proposal)
        self.assertEqual(result.decision, PolicyDecision.DENY)
        self.assertIn("device_not_allowed", result.reason)

    def test_bank_sms_parser(self):
        # Vodafone Cash
        vf_sms = "تم تحويل مبلغ 150.00 جنيه إلى 01012345678. رصيدك الحالي 2000.50 جنيه."
        tx = BankSMSParser.parse_sms("VF-Cash", vf_sms)
        self.assertIsNotNone(tx)
        self.assertEqual(tx.amount_egp, 150.0)
        self.assertEqual(tx.balance_after, 2000.50)

        # InstaPay
        ip_sms = "Transferred EGP 450.00 to Daniel. Available balance EGP 1550.00"
        tx_ip = BankSMSParser.parse_sms("InstaPay", ip_sms)
        self.assertIsNotNone(tx_ip)
        self.assertEqual(tx_ip.amount_egp, 450.0)
        self.assertEqual(tx_ip.balance_after, 1550.00)

    def test_category_router_family_blocked(self):
        category, allowed, reason = CategoryRouter.classify(
            sender_name="Mom",
            sender_relation="mother",
            text="صباح الخير يا ابني",
            is_group=False,
        )
        self.assertEqual(category, MessageCategory.FAMILY)
        self.assertFalse(allowed)  # Must never auto-reply to Mom

    def test_category_router_logistics_allowed(self):
        category, allowed, reason = CategoryRouter.classify(
            sender_name="Koko",
            sender_relation="friend",
            text="انت في القاهرة النهاردة؟",
            is_group=False,
        )
        self.assertEqual(category, MessageCategory.LOGISTICS_PING)
        self.assertTrue(allowed)


if __name__ == "__main__":
    unittest.main()
