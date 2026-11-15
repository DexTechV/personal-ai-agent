"""
core/agent/tool_router.py — Gated tool proposal router (Section 4.1, 4.2).

The LLM never invokes tools directly. It outputs proposals that are:
1. Schema-validated
2. Passed to the Policy Engine (fail-closed chokepoint)
3. Audited before execution
4. Dispatched to the concrete tool runner only when allowed
"""

from __future__ import annotations

import logging
from typing import Any, Callable, Dict, Optional

from core.agent.audit_log import AuditLog
from core.agent.policy_engine import PolicyEngine
from core.models.events import PolicyDecision, PolicyResult, ToolProposal, ToolTier

logger = logging.getLogger(__name__)


class ToolRouter:
    """Dispatches tool proposals strictly through the policy engine."""

    def __init__(
        self,
        policy_engine: PolicyEngine,
        audit_log: AuditLog,
    ) -> None:
        self.policy_engine = policy_engine
        self.audit_log = audit_log
        self._registry: Dict[str, Callable[..., Any]] = {}
        self._schemas: Dict[str, dict[str, Any]] = {}
        self._tiers: Dict[str, ToolTier] = {}

    def register_tool(
        self,
        name: str,
        func: Callable[..., Any],
        tier: ToolTier,
        schema: Optional[dict[str, Any]] = None,
    ) -> None:
        """Register a concrete tool with its tier classification and schema."""
        self._registry[name] = func
        self._tiers[name] = tier
        if schema:
            self._schemas[name] = schema
        logger.info("Registered tool '%s' under tier %s", name, tier.value)

    def route_and_execute(
        self,
        proposal: ToolProposal,
        dry_run: bool = False,
    ) -> dict[str, Any]:
        """
        Evaluate tool proposal against policy engine and execute if allowed.
        Returns execution result dict.
        """
        tool_name = getattr(proposal, "tool", getattr(proposal, "tool_name", ""))
        device_id = getattr(proposal, "origin_device_id", getattr(proposal, "device_id", "unknown"))

        # Step 1: Tool existence check
        if tool_name not in self._registry:
            self.audit_log.append(
                record_type="tool_proposal",
                action=tool_name,
                actor=device_id or "unknown",
                payload={"args": proposal.args},
                decision="DENY",
                reason="TOOL_NOT_FOUND",
            )
            return {
                "success": False,
                "error": f"Tool '{tool_name}' is not registered.",
                "decision": PolicyDecision.DENY.value,
            }

        # Step 2: Policy Engine Evaluation (single chokepoint)
        policy_result: PolicyResult = self.policy_engine.evaluate(proposal)

        # Step 3: Audit log write (BEFORE execution)
        self.audit_log.append(
            record_type="tool_proposal",
            action=tool_name,
            actor=device_id or "unknown",
            payload={"args": proposal.args, "context": proposal.context},
            decision=policy_result.decision.value,
            reason=policy_result.reason,
        )

        # Step 4: Handle decisions
        if policy_result.decision == PolicyDecision.DENY:
            logger.warning("Tool proposal denied: %s (reason: %s)", tool_name, policy_result.reason)
            return {
                "success": False,
                "error": f"Action denied by policy engine: {policy_result.reason}",
                "decision": PolicyDecision.DENY.value,
            }

        if policy_result.decision == PolicyDecision.ALLOW_WITH_CONFIRM:
            logger.info("Tool proposal requires user confirmation: %s", tool_name)
            return {
                "success": False,
                "requires_confirmation": True,
                "confirmation_id": getattr(proposal, "id", "proposal_confirm"),
                "confirm_prompt": f"Confirm: Nadim wants to run {tool_name} with {proposal.args}",
                "decision": PolicyDecision.ALLOW_WITH_CONFIRM.value,
            }

        # Step 5: Allowed. Dry run check
        if dry_run:
            return {
                "success": True,
                "dry_run": True,
                "tool": tool_name,
                "simulated_args": proposal.args,
                "decision": PolicyDecision.ALLOW.value,
            }

        # Step 6: Concrete Execution
        try:
            handler = self._registry[tool_name]
            result = handler(**proposal.args)
            return {
                "success": True,
                "result": result,
                "decision": PolicyDecision.ALLOW.value,
            }
        except Exception as ex:
            logger.exception("Error executing tool %s: %s", tool_name, ex)
            return {
                "success": False,
                "error": f"Tool execution failed: {str(ex)}",
                "decision": PolicyDecision.ALLOW.value,
            }
