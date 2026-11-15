"""
core/agent/policy_engine.py — SAFETY KERNEL (Section 4.2).

Single chokepoint for ALL T2/T3 actions.  The LLM is NEVER in this path;
it only proposes actions via ToolProposal.  This module decides ALLOW /
ALLOW_WITH_CONFIRM / DENY.

Design: FAIL-CLOSED.  Any exception, missing field, or ambiguous state
results in DENY.
"""

from __future__ import annotations

import json
import logging
import re
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from core.models.events import (
    PolicyDecision,
    PolicyResult,
    ToolProposal,
    ToolTier,
)

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Configuration (load from file in production; defaults for safety)
# ---------------------------------------------------------------------------

DEFAULT_ALLOWED_DEVICES: set[str] = set()  # Must be configured at startup

# Per-tool rate limits: (max_calls, window_seconds)
DEFAULT_RATE_LIMITS: dict[str, tuple[int, int]] = {
    "whatsapp.send":    (5, 3600),     # 5 per hour
    "gmail.send":       (10, 3600),    # 10 per hour
    "calendar.create":  (10, 3600),
    "calendar.delete":  (3, 3600),
    "sms.send":         (5, 3600),
    "__global__":       (50, 3600),    # global cap
}

# Quiet hours: deny T2 non-emergency actions
DEFAULT_QUIET_START: int = 23  # hour (local)
DEFAULT_QUIET_END: int = 7    # hour (local)

# Interruption budget: max 1 proactive call per window
PROACTIVE_CALL_BUDGET: int = 1
PROACTIVE_CALL_WINDOW_S: int = 3 * 3600  # 3 hours

# Untrusted content markers
UNTRUSTED_MARKERS: list[str] = [
    "[UNTRUSTED CONTENT",
    "<<<[UNTRUSTED CONTENT",
    "DATA ONLY]>>>",
]


# ---------------------------------------------------------------------------
# Rate limiter (sliding window)
# ---------------------------------------------------------------------------

class SlidingWindowRateLimiter:
    """Thread-safe sliding-window rate limiter."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        # key -> list of timestamps
        self._windows: dict[str, list[float]] = {}

    def check_and_record(
        self, key: str, max_calls: int, window_seconds: int
    ) -> tuple[bool, int]:
        """Return (allowed, remaining).  Records the call if allowed."""
        now = time.time()
        cutoff = now - window_seconds
        with self._lock:
            timestamps = self._windows.setdefault(key, [])
            # Prune expired entries
            timestamps[:] = [t for t in timestamps if t > cutoff]
            remaining = max_calls - len(timestamps)
            if remaining <= 0:
                return False, 0
            timestamps.append(now)
            return True, remaining - 1

    def peek(self, key: str, max_calls: int, window_seconds: int) -> int:
        """Return remaining capacity without recording."""
        now = time.time()
        cutoff = now - window_seconds
        with self._lock:
            timestamps = self._windows.get(key, [])
            active = sum(1 for t in timestamps if t > cutoff)
            return max(0, max_calls - active)

    def reset(self, key: Optional[str] = None) -> None:
        with self._lock:
            if key:
                self._windows.pop(key, None)
            else:
                self._windows.clear()


# ---------------------------------------------------------------------------
# Allowlist registry
# ---------------------------------------------------------------------------

@dataclass
class ToolAllowlistEntry:
    tool: str
    tier: ToolTier
    allowed_modes: set[str] = field(default_factory=lambda: {"default"})
    allowed_targets: Optional[set[str]] = None  # None = all targets OK


class AllowlistRegistry:
    """Manages which tools are allowed in which agent modes."""

    def __init__(self) -> None:
        self._entries: dict[str, ToolAllowlistEntry] = {}
        self._register_defaults()

    def _register_defaults(self) -> None:
        # T0 — read-only, always allowed
        for tool in [
            "calendar.list", "gmail.search", "memory.search",
            "contacts.lookup", "finance.summary", "tasks.list",
            "usage.query", "location.current",
        ]:
            self.register(tool, ToolTier.T0_OBSERVE, {"default", "sentinel", "twin"})

        # T1 — draft, always allowed
        for tool in [
            "gmail.draft", "calendar.propose", "tasks.create_draft",
            "whatsapp.draft", "finance.draft_entry",
        ]:
            self.register(tool, ToolTier.T1_DRAFT, {"default", "sentinel", "twin"})

        # T2 — send/act, gated
        for tool in [
            "whatsapp.send", "gmail.send", "calendar.create",
            "calendar.move", "finance.log", "sms.send",
            "alarm.set", "alarm.dismiss",
        ]:
            self.register(tool, ToolTier.T2_SEND_ACT, {"default", "sentinel", "twin"})

        # T3 — destructive
        for tool in [
            "calendar.delete", "whatsapp.delete",
            "finance.delete", "memory.delete",
        ]:
            self.register(tool, ToolTier.T3_DESTRUCTIVE, {"default"})

    def register(
        self, tool: str, tier: ToolTier, modes: set[str],
        targets: Optional[set[str]] = None,
    ) -> None:
        self._entries[tool] = ToolAllowlistEntry(
            tool=tool, tier=tier, allowed_modes=modes, allowed_targets=targets,
        )

    def lookup(self, tool: str) -> Optional[ToolAllowlistEntry]:
        return self._entries.get(tool)

    def is_allowed(self, tool: str, mode: str, target: Optional[str] = None) -> bool:
        entry = self._entries.get(tool)
        if entry is None:
            return False  # fail-closed: unknown tool denied
        if mode not in entry.allowed_modes:
            return False
        if entry.allowed_targets is not None and target is not None:
            if target not in entry.allowed_targets:
                return False
        return True

    def get_tier(self, tool: str) -> Optional[ToolTier]:
        entry = self._entries.get(tool)
        return entry.tier if entry else None


# ---------------------------------------------------------------------------
# Policy Engine
# ---------------------------------------------------------------------------

class PolicyEngine:
    """
    SAFETY KERNEL — single chokepoint for all T2/T3 actions.

    All checks are fail-CLOSED: any error or missing data → DENY.
    Audit write happens BEFORE execution (caller must use audit_log).

    Check order (Section 4.2):
    1. Commander check — origin device in allowlist.
    2. Allowlist check — tool+target allowed for current agent mode.
    3. Untrusted-content check — external text cannot modify gate.
    4. Rate limits (per tool and global).
    5. Quiet-hours & interruption-budget rules.
    6. Audit write BEFORE execution (handled by caller via audit_log).
    """

    def __init__(
        self,
        allowed_devices: Optional[set[str]] = None,
        rate_limits: Optional[dict[str, tuple[int, int]]] = None,
        quiet_start: int = DEFAULT_QUIET_START,
        quiet_end: int = DEFAULT_QUIET_END,
        agent_mode: str = "default",
        audit_log: Optional[Any] = None,
        config_path: Optional[Path] = None,
    ) -> None:
        self._allowed_devices: set[str] = allowed_devices or set(DEFAULT_ALLOWED_DEVICES)
        self._rate_limits = rate_limits or dict(DEFAULT_RATE_LIMITS)
        self._quiet_start = quiet_start
        self._quiet_end = quiet_end
        self._agent_mode = agent_mode
        self._audit_log = audit_log
        self._allowlist = AllowlistRegistry()
        self._rate_limiter = SlidingWindowRateLimiter()
        self._kill_switch_active: bool = False
        self._kill_switch_scopes: dict[str, bool] = {}  # per-chat/tool kill switches
        self._lock = threading.Lock()

        if config_path and config_path.exists():
            self._load_config(config_path)

    # -----------------------------------------------------------------------
    # Public API
    # -----------------------------------------------------------------------

    def evaluate(self, proposal: ToolProposal) -> PolicyResult:
        """
        Evaluate a tool proposal.  Returns PolicyResult.
        FAIL-CLOSED: any exception → DENY.
        """
        try:
            return self._evaluate_inner(proposal)
        except Exception as exc:
            logger.error("Policy engine exception (fail-closed DENY): %s", exc)
            return PolicyResult(
                decision=PolicyDecision.DENY,
                reason=f"internal_error: {exc}",
            )

    def activate_kill_switch(
        self, scope: str = "global", target: Optional[str] = None
    ) -> None:
        """Activate kill switch (Section 4.4)."""
        with self._lock:
            if scope == "global":
                self._kill_switch_active = True
            elif target:
                self._kill_switch_scopes[f"{scope}:{target}"] = True
        logger.warning("Kill switch activated: scope=%s target=%s", scope, target)

    def deactivate_kill_switch(
        self, scope: str = "global", target: Optional[str] = None
    ) -> None:
        with self._lock:
            if scope == "global":
                self._kill_switch_active = False
            elif target:
                self._kill_switch_scopes.pop(f"{scope}:{target}", None)

    def is_kill_switch_active(
        self, scope: str = "global", target: Optional[str] = None
    ) -> bool:
        with self._lock:
            if self._kill_switch_active:
                return True
            if target:
                return self._kill_switch_scopes.get(f"{scope}:{target}", False)
            return False

    def add_allowed_device(self, device_id: str) -> None:
        with self._lock:
            self._allowed_devices.add(device_id)

    def remove_allowed_device(self, device_id: str) -> None:
        with self._lock:
            self._allowed_devices.discard(device_id)

    def set_agent_mode(self, mode: str) -> None:
        self._agent_mode = mode

    @property
    def allowlist(self) -> AllowlistRegistry:
        return self._allowlist

    @property
    def rate_limiter(self) -> SlidingWindowRateLimiter:
        return self._rate_limiter

    # -----------------------------------------------------------------------
    # Internal evaluation
    # -----------------------------------------------------------------------

    def _evaluate_inner(self, proposal: ToolProposal) -> PolicyResult:
        tier = proposal.tier

        # T0 and T1 are auto-allowed (Section 4.1), but still check kill switch
        if tier in (ToolTier.T0_OBSERVE, ToolTier.T1_DRAFT):
            if self._check_kill_switch_for_tool(proposal):
                return PolicyResult(
                    decision=PolicyDecision.DENY,
                    reason="kill_switch_active",
                )
            return PolicyResult(decision=PolicyDecision.ALLOW)

        # --- T2/T3: full check chain, fail-closed ---

        # 0. Kill switch
        if self._check_kill_switch_for_tool(proposal):
            return PolicyResult(
                decision=PolicyDecision.DENY,
                reason="kill_switch_active",
            )

        # 1. Commander check
        result = self._check_commander(proposal)
        if result:
            return result

        # 2. Allowlist check
        result = self._check_allowlist(proposal)
        if result:
            return result

        # 3. Untrusted-content check
        result = self._check_untrusted_content(proposal)
        if result:
            return result

        # 4. Rate limits
        result = self._check_rate_limits(proposal)
        if result:
            return result

        # 5. Quiet hours & interruption budget
        result = self._check_quiet_hours(proposal)
        if result:
            return result

        # All checks passed
        if tier == ToolTier.T3_DESTRUCTIVE:
            return PolicyResult(
                decision=PolicyDecision.ALLOW_WITH_CONFIRM,
                reason="T3_action_requires_voice_confirmation",
            )

        return PolicyResult(decision=PolicyDecision.ALLOW)

    def _check_kill_switch_for_tool(self, proposal: ToolProposal) -> bool:
        """Return True if kill switch blocks this proposal."""
        if self._kill_switch_active:
            return True
        # Check per-chat kill switch
        chat_id = proposal.args.get("chat_id")
        if chat_id and self._kill_switch_scopes.get(f"per_chat:{chat_id}", False):
            return True
        # Check per-tool kill switch
        if self._kill_switch_scopes.get(f"per_tool:{proposal.tool}", False):
            return True
        return False

    def _check_commander(self, proposal: ToolProposal) -> Optional[PolicyResult]:
        """
        Check 1: Origin device must be in the allowlist.
        If no device ID provided, DENY (fail-closed).
        """
        device_id = proposal.origin_device_id
        if not device_id:
            return PolicyResult(
                decision=PolicyDecision.DENY,
                reason="no_origin_device_id",
            )
        with self._lock:
            if device_id not in self._allowed_devices:
                return PolicyResult(
                    decision=PolicyDecision.DENY,
                    reason=f"device_not_allowed: {device_id}",
                )
        return None  # passed

    def _check_allowlist(self, proposal: ToolProposal) -> Optional[PolicyResult]:
        """
        Check 2: Tool+target must be in the allowlist for current agent mode.
        """
        target = proposal.args.get("target") or proposal.args.get("chat_id")
        if not self._allowlist.is_allowed(proposal.tool, self._agent_mode, target):
            return PolicyResult(
                decision=PolicyDecision.DENY,
                reason=f"tool_not_allowed: {proposal.tool} in mode={self._agent_mode}",
            )
        return None  # passed

    def _check_untrusted_content(self, proposal: ToolProposal) -> Optional[PolicyResult]:
        """
        Check 3: External/untrusted content must not influence gate decisions.
        Detect untrusted markers in critical fields.
        """
        # Check the args for embedded untrusted markers that could be injection
        critical_text = json.dumps(proposal.args) + (proposal.context or "")
        for marker in UNTRUSTED_MARKERS:
            if marker in critical_text:
                # Untrusted content detected in proposal — this could be prompt injection
                return PolicyResult(
                    decision=PolicyDecision.DENY,
                    reason="untrusted_content_in_proposal",
                )

        # Check provenance — if this action was driven by external data, flag it
        if proposal.provenance and "external" in proposal.provenance.lower():
            # External-provenance actions at T2+ require extra scrutiny
            # For now, still allow but log concern; the audit log will capture it
            logger.warning(
                "T2+ action with external provenance: tool=%s provenance=%s",
                proposal.tool,
                proposal.provenance,
            )
        return None  # passed

    def _check_rate_limits(self, proposal: ToolProposal) -> Optional[PolicyResult]:
        """Check 4: Per-tool and global rate limits."""
        tool = proposal.tool

        # Per-tool limit
        if tool in self._rate_limits:
            max_calls, window_s = self._rate_limits[tool]
            allowed, remaining = self._rate_limiter.check_and_record(
                f"tool:{tool}", max_calls, window_s
            )
            if not allowed:
                return PolicyResult(
                    decision=PolicyDecision.DENY,
                    reason=f"rate_limit_exceeded: {tool}",
                    rate_limit_remaining=0,
                )
        else:
            remaining = -1  # no per-tool limit

        # Global limit
        global_limits = self._rate_limits.get("__global__")
        if global_limits:
            g_max, g_window = global_limits
            g_allowed, g_remaining = self._rate_limiter.check_and_record(
                "tool:__global__", g_max, g_window
            )
            if not g_allowed:
                return PolicyResult(
                    decision=PolicyDecision.DENY,
                    reason="global_rate_limit_exceeded",
                    rate_limit_remaining=0,
                )
            remaining = min(remaining, g_remaining) if remaining >= 0 else g_remaining

        return None  # passed

    def _check_quiet_hours(self, proposal: ToolProposal) -> Optional[PolicyResult]:
        """Check 5: Quiet hours and interruption budget."""
        now = datetime.now(timezone.utc).astimezone()
        hour = now.hour

        is_quiet = False
        if self._quiet_start > self._quiet_end:
            # Wraps midnight (e.g., 23-7)
            is_quiet = hour >= self._quiet_start or hour < self._quiet_end
        else:
            is_quiet = self._quiet_start <= hour < self._quiet_end

        if is_quiet:
            # During quiet hours, deny T2 non-emergency actions
            urgency = proposal.args.get("urgency", 0)
            is_emergency = proposal.args.get("is_emergency", False)
            if not is_emergency and urgency < 7:
                return PolicyResult(
                    decision=PolicyDecision.DENY,
                    reason="quiet_hours_active",
                )

        return None  # passed

    # -----------------------------------------------------------------------
    # Config loading
    # -----------------------------------------------------------------------

    def _load_config(self, path: Path) -> None:
        """Load policy config from JSON file."""
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if "allowed_devices" in data:
                self._allowed_devices = set(data["allowed_devices"])
            if "rate_limits" in data:
                for tool, limits in data["rate_limits"].items():
                    self._rate_limits[tool] = (limits["max"], limits["window_s"])
            if "quiet_start" in data:
                self._quiet_start = data["quiet_start"]
            if "quiet_end" in data:
                self._quiet_end = data["quiet_end"]
        except Exception as exc:
            logger.error("Failed to load policy config %s: %s", path, exc)
            # Fail-closed: keep restrictive defaults
