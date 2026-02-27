"""
OpenAI Agents SDK integration for Neo4j Agent Memory.

Mirrors neo4j_agent_memory.integrations.openai_agents: same nodes/relationships
(Conversation, Message, Entity, Preference, Fact, ReasoningTrace, etc.) and
tools (search_memory, save_preference, recall_preferences, search_entities).
"""

from __future__ import annotations

import asyncio
import json
import logging
from typing import TYPE_CHECKING, Any

logger = logging.getLogger(__name__)

try:
    from neo4j_agent_memory.integrations.openai_agents import (
        Neo4jOpenAIMemory,
        create_memory_tools as _create_memory_tools,
        record_agent_trace as _record_agent_trace,
    )
    _OPENAI_AGENTS_AVAILABLE = True
except ImportError:
    _OPENAI_AGENTS_AVAILABLE = False
    Neo4jOpenAIMemory = None  # type: ignore[misc, assignment]
    _create_memory_tools = None
    _record_agent_trace = None

if TYPE_CHECKING:
    from neo4j_agent_memory import MemoryClient


def create_memory_tools(memory: "Neo4jOpenAIMemory") -> list[dict]:
    """Create OpenAI-format function tools for memory (search_memory, save_preference, etc.)."""
    if not _OPENAI_AGENTS_AVAILABLE or _create_memory_tools is None:
        return []
    return _create_memory_tools(memory)


async def execute_memory_tool(
    memory: "Neo4jOpenAIMemory",
    tool_name: str,
    arguments: dict[str, Any],
) -> str:
    """Execute a memory tool by name and return JSON string result."""
    if not _OPENAI_AGENTS_AVAILABLE or memory is None:
        return json.dumps({"error": "neo4j-agent-memory not available"})
    if tool_name == "search_memory":
        results = await memory.search(
            query=arguments["query"],
            limit=arguments.get("limit", 5),
        )
        return json.dumps({"results": results})
    if tool_name == "save_preference":
        await memory.add_preference(
            category=arguments["category"],
            preference=arguments["preference"],
        )
        return json.dumps({
            "status": "saved",
            "category": arguments["category"],
            "preference": arguments["preference"],
        })
    if tool_name == "recall_preferences":
        prefs = await memory.search_preferences(
            query=arguments["query"],
            category=arguments.get("category"),
        )
        return json.dumps({
            "preferences": [
                {"category": p.category, "preference": p.preference, "id": str(p.id)}
                for p in prefs
            ]
        })
    if tool_name == "search_entities":
        entity_types = [arguments["entity_type"]] if arguments.get("entity_type") else None
        entities = await memory._client.long_term.search_entities(
            query=arguments["query"],
            entity_types=entity_types,
            limit=arguments.get("limit", 5),
        )
        results = []
        for e in entities:
            t = e.type.value if hasattr(e.type, "value") else str(e.type)
            results.append({
                "name": getattr(e, "display_name", e.name),
                "type": t,
                "description": getattr(e, "description", "") or "",
            })
        return json.dumps({"entities": results})
    return json.dumps({"error": f"Unknown tool: {tool_name}"})


async def record_agent_trace(
    memory: "Neo4jOpenAIMemory",
    messages: list[dict],
    task: str,
    tool_calls: list[dict] | None = None,
    outcome: str | None = None,
    success: bool = True,
) -> Any:
    """Record an agent run as a reasoning trace (ReasoningTrace, ReasoningStep, ToolCall)."""
    if not _OPENAI_AGENTS_AVAILABLE or _record_agent_trace is None:
        return None
    return await _record_agent_trace(
        memory=memory,
        messages=messages,
        task=task,
        tool_calls=tool_calls,
        outcome=outcome,
        success=success,
    )


def run_memory_tool_sync(
    memory: "Neo4jOpenAIMemory",
    tool_name: str,
    arguments: dict[str, Any],
) -> str:
    """
    Run execute_memory_tool from sync code (e.g. SDK tool callback).
    Uses the current event loop or creates one.
    """
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(execute_memory_tool(memory, tool_name, arguments))
    future = asyncio.run_coroutine_threadsafe(
        execute_memory_tool(memory, tool_name, arguments),
        loop,
    )
    return future.result(timeout=30)


def make_agent_memory_tools(memory: "Neo4jOpenAIMemory"):
    """
    Return a list of OpenAI Agents SDK function_tool callables that close over `memory`.
    Use with Agent(tools=[...] + make_agent_memory_tools(memory)).
    """
    if not _OPENAI_AGENTS_AVAILABLE or memory is None:
        return []
    from agents import function_tool

    @function_tool
    def search_memory(query: str, limit: int = 5) -> str:
        """Search conversation history, entity knowledge, and preferences for relevant information."""
        return run_memory_tool_sync(memory, "search_memory", {"query": query, "limit": limit})

    @function_tool
    def save_preference(category: str, preference: str) -> str:
        """Save a user preference to long-term memory for future reference."""
        return run_memory_tool_sync(memory, "save_preference", {"category": category, "preference": preference})

    @function_tool
    def recall_preferences(query: str, category: str | None = None) -> str:
        """Recall user preferences from memory by category or search query."""
        args: dict = {"query": query}
        if category:
            args["category"] = category
        return run_memory_tool_sync(memory, "recall_preferences", args)

    @function_tool
    def search_entities(
        query: str,
        entity_type: str | None = None,
        limit: int = 5,
    ) -> str:
        """Search for entities (people, places, organizations) in the knowledge graph."""
        args: dict = {"query": query, "limit": limit}
        if entity_type:
            args["entity_type"] = entity_type
        return run_memory_tool_sync(memory, "search_entities", args)

    return [search_memory, save_preference, recall_preferences, search_entities]


__all__ = [
    "Neo4jOpenAIMemory",
    "create_memory_tools",
    "execute_memory_tool",
    "record_agent_trace",
    "run_memory_tool_sync",
    "make_agent_memory_tools",
]
