"""
core/tools/base.py — Base tool class for Project Nadim.

Every tool inherits from BaseTool. Provides:
- Tool tier classification (T0–T3)
- JSON schema validation for parameters
- Dry-run mode
- Standard execute/validate/describe interface
"""

from __future__ import annotations

import json
import logging
from abc import ABC, abstractmethod
from datetime import datetime
from enum import Enum
from typing import Any, ClassVar, Optional

from pydantic import BaseModel, Field, ValidationError

logger = logging.getLogger(__name__)


# ── Tool Tiers (Section 4.1) ────────────────────────────────────────

class ToolTier(str, Enum):
    T0_OBSERVE = "T0"      # Read-only. Auto-allowed.
    T1_DRAFT = "T1"         # Creates artifacts. Auto-allowed. Never leaves machine.
    T2_SEND_ACT = "T2"     # Sends/acts. Requires policy engine gates.
    T3_DESTRUCTIVE = "T3"  # Destructive/irreversible. Requires voice confirmation.


# ── Tool Result ──────────────────────────────────────────────────────

class ToolResult(BaseModel):
    """Standardized result from tool execution."""
    success: bool
    data: Any = None
    error: Optional[str] = None
    dry_run: bool = False
    tool_name: str = ""
    tier: str = ""
    execution_time_ms: float = 0.0
    ts: datetime = Field(default_factory=datetime.utcnow)

    def to_llm_str(self) -> str:
        """Format result for the LLM context."""
        if self.dry_run:
            return f"[DRY RUN] {self.tool_name}: {json.dumps(self.data, default=str, ensure_ascii=False)}"
        if self.success:
            return f"{self.tool_name}: {json.dumps(self.data, default=str, ensure_ascii=False)}"
        return f"{self.tool_name} ERROR: {self.error}"


# ── Parameter Schema ─────────────────────────────────────────────────

class ToolParameter(BaseModel):
    """Describes a single tool parameter for JSON-schema generation."""
    name: str
    type: str = "string"  # string, integer, number, boolean, array, object
    description: str = ""
    required: bool = False
    default: Any = None
    enum: Optional[list[str]] = None
    items_type: Optional[str] = None  # For array type


# ── Base Tool ────────────────────────────────────────────────────────

class BaseTool(ABC):
    """
    Abstract base class for all Nadim tools.

    Every tool must declare:
    - name: unique tool identifier (e.g. 'calendar.list')
    - description: what this tool does (for LLM tool selection)
    - tier: ToolTier classification
    - parameters: list of ToolParameter for schema validation

    Subclasses implement _execute(args) with the real logic.
    """

    name: ClassVar[str] = ""
    description: ClassVar[str] = ""
    tier: ClassVar[ToolTier] = ToolTier.T0_OBSERVE
    parameters: ClassVar[list[ToolParameter]] = []

    def __init__(self) -> None:
        if not self.name:
            raise ValueError(f"{self.__class__.__name__} must define 'name'")

    # ── Public API ───────────────────────────────────────────────────

    async def execute(self, args: dict[str, Any], dry_run: bool = False) -> ToolResult:
        """
        Validate arguments, then execute (or dry-run).

        This is the entry point used by the tool_router AFTER the policy engine
        has approved the action. The policy engine is responsible for tier-based
        gating; this method does NOT check tiers.
        """
        import time

        start = time.monotonic()

        # Validate args against declared parameter schema
        validation_error = self.validate_args(args)
        if validation_error:
            return ToolResult(
                success=False,
                error=f"Validation error: {validation_error}",
                tool_name=self.name,
                tier=self.tier.value,
                dry_run=dry_run,
            )

        # Apply defaults for missing optional args
        args = self._apply_defaults(args)

        if dry_run:
            result_data = await self._dry_run(args)
            elapsed = (time.monotonic() - start) * 1000
            return ToolResult(
                success=True,
                data=result_data,
                tool_name=self.name,
                tier=self.tier.value,
                dry_run=True,
                execution_time_ms=elapsed,
            )

        try:
            result_data = await self._execute(args)
            elapsed = (time.monotonic() - start) * 1000
            return ToolResult(
                success=True,
                data=result_data,
                tool_name=self.name,
                tier=self.tier.value,
                execution_time_ms=elapsed,
            )
        except Exception as e:
            elapsed = (time.monotonic() - start) * 1000
            logger.error("Tool %s execution failed: %s", self.name, e, exc_info=True)
            return ToolResult(
                success=False,
                error=str(e),
                tool_name=self.name,
                tier=self.tier.value,
                execution_time_ms=elapsed,
            )

    def validate_args(self, args: dict[str, Any]) -> Optional[str]:
        """
        Validate args against declared parameters.
        Returns None if valid, or an error string.
        """
        # Check required params
        for param in self.parameters:
            if param.required and param.name not in args:
                return f"Missing required parameter: '{param.name}'"

        # Type validation
        type_map: dict[str, type | tuple[type, ...]] = {
            "string": str,
            "integer": int,
            "number": (int, float),
            "boolean": bool,
            "array": list,
            "object": dict,
        }

        for param in self.parameters:
            if param.name not in args:
                continue
            value = args[param.name]
            if value is None:
                continue

            expected_types = type_map.get(param.type)
            if expected_types and not isinstance(value, expected_types):
                return (
                    f"Parameter '{param.name}' must be {param.type}, "
                    f"got {type(value).__name__}"
                )

            # Enum validation
            if param.enum and value not in param.enum:
                return (
                    f"Parameter '{param.name}' must be one of {param.enum}, "
                    f"got '{value}'"
                )

        # Reject unknown parameters (schema-strict)
        declared_names = {p.name for p in self.parameters}
        unknown = set(args.keys()) - declared_names
        if unknown:
            return f"Unknown parameters: {unknown}"

        return None

    def get_json_schema(self) -> dict[str, Any]:
        """Generate JSON schema for LLM tool calling."""
        properties: dict[str, Any] = {}
        required: list[str] = []

        for param in self.parameters:
            prop: dict[str, Any] = {
                "type": param.type,
                "description": param.description,
            }
            if param.enum:
                prop["enum"] = param.enum
            if param.items_type and param.type == "array":
                prop["items"] = {"type": param.items_type}
            if param.default is not None:
                prop["default"] = param.default
            properties[param.name] = prop

            if param.required:
                required.append(param.name)

        return {
            "name": self.name,
            "description": self.description,
            "parameters": {
                "type": "object",
                "properties": properties,
                "required": required,
            },
        }

    def describe(self) -> dict[str, Any]:
        """Full tool descriptor for LLM system prompt / tool listing."""
        return {
            "name": self.name,
            "description": self.description,
            "tier": self.tier.value,
            "schema": self.get_json_schema(),
        }

    # ── Private / Override ───────────────────────────────────────────

    @abstractmethod
    async def _execute(self, args: dict[str, Any]) -> Any:
        """Implement the actual tool logic. Raise on failure."""
        ...

    async def _dry_run(self, args: dict[str, Any]) -> Any:
        """
        Default dry-run: returns a preview of what would happen.
        Override for more detailed previews.
        """
        return {
            "action": self.name,
            "args": args,
            "preview": f"Would execute {self.name} with args: {args}",
        }

    def _apply_defaults(self, args: dict[str, Any]) -> dict[str, Any]:
        """Fill in default values for missing optional parameters."""
        filled = dict(args)
        for param in self.parameters:
            if param.name not in filled and param.default is not None:
                filled[param.name] = param.default
        return filled


# ── Tool Registry ────────────────────────────────────────────────────

class ToolRegistry:
    """
    Central registry of all available tools.
    The tool_router uses this to find and invoke tools.
    """

    def __init__(self) -> None:
        self._tools: dict[str, BaseTool] = {}

    def register(self, tool: BaseTool) -> None:
        """Register a tool instance."""
        if tool.name in self._tools:
            logger.warning("Tool '%s' already registered; overwriting.", tool.name)
        self._tools[tool.name] = tool
        logger.info("Registered tool: %s (tier %s)", tool.name, tool.tier.value)

    def get(self, name: str) -> Optional[BaseTool]:
        """Get a tool by name."""
        return self._tools.get(name)

    def list_tools(self) -> list[dict[str, Any]]:
        """List all registered tools for LLM."""
        return [t.describe() for t in self._tools.values()]

    def list_by_tier(self, tier: ToolTier) -> list[BaseTool]:
        """List tools filtered by tier."""
        return [t for t in self._tools.values() if t.tier == tier]

    @property
    def all_tools(self) -> dict[str, BaseTool]:
        return dict(self._tools)


# Module-level default registry
_default_registry = ToolRegistry()


def get_registry() -> ToolRegistry:
    """Get the default tool registry."""
    return _default_registry


def register_tool(tool: BaseTool) -> BaseTool:
    """Register a tool in the default registry."""
    _default_registry.register(tool)
    return tool
