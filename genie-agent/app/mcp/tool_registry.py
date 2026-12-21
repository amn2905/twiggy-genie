"""Converts live discovered MCP tool schemas into provider-agnostic ToolDefinitions."""

from __future__ import annotations

from typing import Any

from app.llm.base import ToolDefinition

# Never expose identity or approval bypass parameters even if a tool schema ever drifted.
_STRIPPED_PARAM_NAMES = frozenset(
    {
        "user_id",
        "override_budget",
        "budget_override_approved",
        "high_value_approved",
        "confirm_high_value",
        "skip_confirmation",
    }
)


def build_tool_registry(mcp_tools: list[Any]) -> tuple[list[ToolDefinition], dict[str, dict[str, Any]]]:
    """Return `(llm_tool_definitions, schema_map_by_name)` from live MCP `tools/list`."""
    definitions: list[ToolDefinition] = []
    schema_map: dict[str, dict[str, Any]] = {}

    for tool in mcp_tools:
        name = str(tool.name)
        raw_schema = dict(getattr(tool, "inputSchema", None) or {"type": "object", "properties": {}})
        props = {
            k: v
            for k, v in (raw_schema.get("properties") or {}).items()
            if k not in _STRIPPED_PARAM_NAMES
        }
        required = [r for r in (raw_schema.get("required") or []) if r in props]
        clean_schema: dict[str, Any] = {
            "type": "object",
            "properties": props,
            "required": required,
        }
        description = str(getattr(tool, "description", "") or f"Invoke MCP tool {name}")

        definitions.append(
            ToolDefinition(name=name, description=description, parameters=clean_schema)
        )
        schema_map[name] = clean_schema

    return definitions, schema_map
