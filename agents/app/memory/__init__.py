"""
Unified memory package for the app.

The legacy simple Neo4j layer (app.memory.neo4j + graph/) has been removed.
All active memory usage now goes through:

- app.memory.agent_client          -> builds neo4j-agent-memory MemoryClient
- app.memory.integrations.*        -> framework-specific wrappers (OpenAI Agents, etc.)
"""

__all__: list[str] = []
