"""
Build Neo4j Agent Memory client from app env (NEO4J_*, OPENAI_API_KEY).

Uses neo4j-agent-memory for full schema: Conversation, Message, Entity,
Preference, Fact, ReasoningTrace, ReasoningStep, ToolCall, Tool, etc.
"""

import logging
import os
from typing import Any

logger = logging.getLogger(__name__)


def _memory_settings_from_env() -> Any:
    """Build MemorySettings from NEO4J_* and OPENAI_API_KEY."""
    from pydantic import SecretStr
    from neo4j_agent_memory import MemorySettings
    from neo4j_agent_memory.config.settings import Neo4jConfig, EmbeddingConfig, EmbeddingProvider

    uri = os.getenv("NEO4J_URI", "bolt://localhost:7687")
    username = os.getenv("NEO4J_USERNAME", "neo4j")
    password = os.getenv("NEO4J_PASSWORD", "")
    database = os.getenv("NEO4J_DATABASE", "neo4j")  # Aura uses instance id, e.g. f5e8b481
    api_key = os.getenv("OPENAI_API_KEY", "")

    if not password:
        raise ValueError("NEO4J_PASSWORD is required for neo4j-agent-memory")

    return MemorySettings(
        neo4j=Neo4jConfig(
            uri=uri,
            username=username,
            password=SecretStr(password),
            database=database,
        ),
        embedding=EmbeddingConfig(
            provider=EmbeddingProvider.OPENAI,
            model="text-embedding-3-small",
            api_key=SecretStr(api_key) if api_key else None,
        ),
    )


def is_agent_memory_available() -> bool:
    """True if NEO4J_* and optional OPENAI_API_KEY are set and package is importable."""
    if not (os.getenv("NEO4J_URI") and os.getenv("NEO4J_PASSWORD")):
        return False
    try:
        from neo4j_agent_memory import MemoryClient, MemorySettings  # noqa: F401
        return True
    except ImportError:
        return False


async def _bootstrap_reasoning_schema(client: Any) -> None:
    """
    Create the USES_TOOL relationship type once so Neo4j stops warning
    'relationship type does not exist' on GET_TRACE_WITH_STEPS.
    Uses the package's reasoning API with a dedicated bootstrap session.
    """
    try:
        trace = await client.reasoning.start_trace(
            session_id="__schema_bootstrap__",
            task="Schema bootstrap: create USES_TOOL relationship type",
            generate_embedding=False,
        )
        step = await client.reasoning.add_step(
            trace_id=trace.id,
            thought="Bootstrap",
            action="Create USES_TOOL type",
            generate_embedding=False,
        )
        await client.reasoning.record_tool_call(
            step_id=step.id,
            tool_name="__bootstrap__",
            arguments={},
            result="ok",
            status="success",
        )
        await client.reasoning.complete_trace(
            trace_id=trace.id,
            outcome="Bootstrap complete",
            success=True,
        )
        logger.debug("Neo4j Agent Memory: USES_TOOL relationship type bootstrapped")
    except Exception as e:  # pylint: disable=broad-except
        logger.debug("Neo4j Agent Memory bootstrap (USES_TOOL) skipped: %s", e)


async def create_agent_memory_client():
    """
    Create and connect a MemoryClient (async context manager).
    Caller must use: async with (await create_agent_memory_client()) as client:
    or hold the client and close it on shutdown.
    """
    from neo4j_agent_memory import MemoryClient

    settings = _memory_settings_from_env()
    client = MemoryClient(settings)
    await client.connect()
    await _bootstrap_reasoning_schema(client)
    return client
