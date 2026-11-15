"""
desktop/boot.py — Project Nadim Master Bootstrapper (Section 5.1).

Orchestrates full boot sequence:
1. Loads core markdown files (IDENTITY, USER, BOUNDARIES, etc.)
2. Initializes PolicyEngine & Hash-Chained AuditLog (Safety Kernel)
3. Boots MemoryStore & Daily Consolidator
4. Boots ContextEngine (location, lectures, app usage, interruptibility)
5. Boots FinanceLedger & Egyptian Bank SMS Parsers
6. Boots DigitalTwinEngine (safe WhatsApp inline replies)
7. Boots SmartAlarmCoordinator & MorningBriefEngine
8. Boots SentinelWatchdog (account security / hack monitor)
9. Starts Tailscale BridgeServer for Android phone connectivity
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("NadimBoot")

# Add project root to path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.agent.audit_log import AuditLog
from core.agent.policy_engine import PolicyEngine
from core.agent.prompt_builder import PromptBuilder
from core.agent.tool_router import ToolRouter
from core.brief.morning import MorningBriefEngine
from core.context.engine import ContextEngine
from core.memory.consolidate import MemoryConsolidator
from core.memory.store import MemoryStore
from core.models.events import ToolTier
from core.sentinel.alarm import SmartAlarmCoordinator
from core.sentinel.watchdog import SentinelWatchdog
from core.tools.calendar import CalendarService
from core.tools.finance import BankSMSParser, FinanceLedger
from core.tools.tasks import AcademicEngine
from core.twin.engine import DigitalTwinEngine
from core.twin.send_gate import TwinSendGate
from desktop.bridge_server import BridgeServer


class NadimSystem:
    """The unified runtime container for Project Nadim."""

    def __init__(self, base_dir: Path) -> None:
        self.base_dir = base_dir
        self.data_dir = base_dir / "data"
        self.data_dir.mkdir(parents=True, exist_ok=True)

        logger.info("==================================================")
        logger.info("   Starting Project Nadim — AI Chief of Staff     ")
        logger.info("==================================================")

        # 1. Safety Kernel & Audit
        audit_file = self.data_dir / "audit.jsonl"
        self.audit_log = AuditLog(audit_file)
        self.policy_engine = PolicyEngine(allowed_devices={"daniels_laptop", "daniels_phone"})
        self.tool_router = ToolRouter(self.policy_engine, self.audit_log)
        logger.info("[M1] Safety Kernel and Audit Log online.")

        # 2. Prompt Builder & Knowledge Core
        # Check if core files are in parent or current
        core_files_dir = base_dir.parent if (base_dir.parent / "IDENTITY.md").exists() else base_dir
        self.prompt_builder = PromptBuilder(core_files_dir)
        logger.info("[M1] Core knowledge files indexed from %s.", core_files_dir)

        # 3. Explicit Memory Store & Consolidator
        mem_db = self.data_dir / "memory.db"
        self.memory_store = MemoryStore(mem_db)
        self.consolidator = MemoryConsolidator(
            daily_log_dir=self.data_dir / "daily",
            core_files_dir=core_files_dir,
            memory_store=self.memory_store,
        )
        logger.info("[M1] Memory Store & Nightly Consolidator loaded.")

        # 4. Context Engine
        self.context_engine = ContextEngine()
        logger.info("[M1] Context Engine ready (lecture tracking, IG scrolling & interruption tuning).")

        # 5. Finance Ledger
        fin_db = self.data_dir / "finance.db"
        self.finance_ledger = FinanceLedger(fin_db)
        logger.info("[M1] Finance Ledger initialized with Egyptian banking rules.")

        # 6. Academic Engine & Calendar
        self.academic_engine = AcademicEngine(self.data_dir / "academics.db")
        self.calendar = CalendarService()

        # Register tools in router
        self.tool_router.register_tool("calendar.create", self.calendar.create_event, ToolTier.T2_SEND_ACT)
        self.tool_router.register_tool("calendar.delete", self.calendar.delete_event, ToolTier.T3_DESTRUCTIVE)

        # 7. Digital Twin
        self.send_gate = TwinSendGate(self.audit_log)
        self.twin_engine = DigitalTwinEngine(self.send_gate)
        logger.info("[M1] Digital Twin Reply Engine armed with safety gates.")

        # 8. Sentinel Watchdog & Smart Alarm
        self.alarm_coordinator = SmartAlarmCoordinator()
        self.sentinel_watchdog = SentinelWatchdog()
        self.morning_brief_engine = MorningBriefEngine()
        logger.info("[M1] Sentinel Security Watchdog & Smart Alarm active.")

        # 9. Phone Bridge Server
        self.bridge_server = BridgeServer(
            auth_token="nadim_device_paired_token",
            context_engine=self.context_engine,
            twin_engine=self.twin_engine,
            finance_ledger=self.finance_ledger,
        )
        logger.info("[M2] Android Bridge WebSocket Server ready.")
        logger.info("Project Nadim successfully booted and ready to serve Daniel!")


def main() -> None:
    nadim = NadimSystem(PROJECT_ROOT)


if __name__ == "__main__":
    main()
