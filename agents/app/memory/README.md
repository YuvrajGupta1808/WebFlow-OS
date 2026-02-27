# Agent memory (Neo4j)

Two modes:

1. **Simple (no extra deps)** – `neo4j.py` + `graph/`: `User`, `AgentNote`, `Preference` and `HAS_NOTE`, `HAS_PREFERENCE`. Used when `neo4j-agent-memory` is not configured.
2. **Full (neo4j-agent-memory)** – When `NEO4J_URI` and `NEO4J_PASSWORD` are set and the package is installed, the app uses the full schema: **Conversation, Message, Entity, Preference, Fact, ReasoningTrace, ReasoningStep, ToolCall, Tool, Extractor, Schema** and relationships **HAS_MESSAGE, NEXT_MESSAGE, FIRST_MESSAGE, MENTIONS, RELATED_TO, SAME_AS, HAS_STEP, USES_TOOL, INSTANCE_OF, INITIATED_BY, TRIGGERED_BY, EXTRACTED_FROM, EXTRACTED_BY, ABOUT**. Short-term and reasoning live in Neo4j; the ChatKit agent gets `search_memory`, `save_preference`, `recall_preferences`, `search_entities` tools.

## Layout

| Layer | Role |
|-------|------|
| **`neo4j.py`** | Simple long-term API (notes/preferences). No Cypher here. |
| **`graph/`** | Cypher in `queries.py`, driver in `client.py`, `ensure_schema` in `schema.py`. |
| **`agent_client.py`** | Builds `MemorySettings` from env; `create_agent_memory_client()` for full schema. |
| **`integrations/openai_agents.py`** | Wraps `Neo4jOpenAIMemory`, `create_memory_tools`, `execute_memory_tool`, `record_agent_trace`; `make_agent_memory_tools(memory)` for SDK `function_tool` list. |

## Usage

- **Simple:** `from app.memory.neo4j import store_agent_note, search_agent_notes, store_user_preference, search_user_preferences`
- **Full:** `MemoryClient` is created in app lifespan when `is_agent_memory_available()`; ChatKit gets `memory_client` in context and uses `Neo4jOpenAIMemory` + `make_agent_memory_tools(memory)` for the agent.
- **Startup (simple schema):** `from app.memory.neo4j import ensure_schema` then `ensure_schema()`
