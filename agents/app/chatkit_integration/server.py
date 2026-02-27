"""
ChatKit server that bridges ChatKit threads to the base Agents SDK chat agent.

When a Neo4j Agent Memory client is in context (full schema: Conversation, Message,
Entity, Preference, Fact, ReasoningTrace, etc.), the agent uses that for short-term,
long-term, and reasoning memory.

When memory is used:
- Each user and assistant message is persisted via memory.save_message() (Conversation, Message, Entity).
- After each turn, record_agent_trace() is called so ReasoningTrace, ReasoningStep, ToolCall, Tool nodes are stored.
"""

from __future__ import annotations

import json
import logging
import os
from typing import Any, AsyncIterator

from agents import Agent, Runner, function_tool
from chatkit.agents import AgentContext, simple_to_agent_input, stream_agent_response
from chatkit.server import ChatKitServer
from chatkit.store import Store, NotFoundError
from chatkit.types import (
    AssistantMessageContentPartDone,
    ThreadMetadata,
    ThreadStreamEvent,
    UserMessageItem,
)
from tavily import TavilyClient

from app.chat_agent import base_agent
from app.chat_agent.n1_browser_agent import browse_with_n1  # TODO: Re-enable when ready
from app.yutori_tools import create_browsing_task, create_research_task
from app.chatkit_integration.store import InMemoryChatKitStore

logger = logging.getLogger(__name__)

# Initialize Tavily client
TAVILY_API_KEY = os.getenv("TAVILY_API_KEY", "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")
tavily_client = TavilyClient(api_key=TAVILY_API_KEY)


def _user_message_text(item: UserMessageItem | None) -> str:
    """Extract plain text from the current user message for storage."""
    if not item or not getattr(item, "content", None):
        return ""
    content = item.content
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list) and content:
        parts = []
        for part in content:
            if isinstance(part, dict) and "text" in part:
                parts.append(part.get("text") or "")
            elif hasattr(part, "text"):
                parts.append(getattr(part, "text", "") or "")
            else:
                parts.append(str(part))
        return " ".join(parts).strip() if parts else ""
    return ""


def _input_item_content_to_str(content: Any) -> str:
    """Extract plain text from an input item content (string or list of parts)."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for part in content:
            if isinstance(part, dict) and part.get("type") == "input_text":
                parts.append(part.get("text", ""))
            elif isinstance(part, dict) and "text" in part:
                parts.append(part["text"])
        return " ".join(parts) if parts else ""
    return ""


def _run_result_to_trace_messages(
    result: Any,
    user_text: str,
    assistant_text: str,
) -> list[dict[str, Any]]:
    """Build a messages list for record_agent_trace from run result, with fallback to minimal [user, assistant]."""
    messages: list[dict[str, Any]] = []
    try:
        input_list = result.to_input_list()
    except Exception:
        input_list = []
    if not input_list:
        return [
            {"role": "user", "content": user_text or "(no input)"},
            {"role": "assistant", "content": assistant_text or "(no response)"},
        ]
    for item in input_list:
        if not isinstance(item, dict):
            continue
        role = item.get("role") or item.get("type")
        if role in ("user", "assistant", "system"):
            content = _input_item_content_to_str(item.get("content", ""))
            msg: dict[str, Any] = {"role": role, "content": content}
            if item.get("tool_calls"):
                msg["tool_calls"] = item["tool_calls"]
            messages.append(msg)
        elif item.get("type") == "function_call":
            # Represent as assistant message with tool_calls so the tracer records them
            messages.append({
                "role": "assistant",
                "content": "",
                "tool_calls": [{
                    "id": item.get("call_id", ""),
                    "function": {
                        "name": item.get("name", "unknown"),
                        "arguments": item.get("arguments", "{}"),
                    },
                }],
            })
        elif item.get("type") == "function_call_output":
            messages.append({"role": "tool", "content": item.get("output", "")})
    if not messages:
        messages = [
            {"role": "user", "content": user_text or "(no input)"},
            {"role": "assistant", "content": assistant_text or "(no response)"},
        ]
    return messages


BASE_INSTRUCTIONS = """You are a text-based assistant that works alongside a voice agent. Users interact with you directly via chat, and the voice agent may also ask you questions on behalf of the user.

## Your Capabilities

### 1. create_browsing_task (Yutori) - USE THIS FOR EVERYTHING
Launch a cloud browser to find information and navigate websites:
- "Find winning hackathon projects"
- "Research quantum computing" 
- "Get latest AI news"
- "Go to devpost.com and find projects"
- "Search for anything"
- "Analyze market trends"

**USE THIS FOR ALL WEB TASKS** - It handles both browsing and research
**Returns immediately:** Task ID, notifies when complete (1-5 min)
**Default max_steps:** 5
**If no specific URL:** Use google.com as start_url

### 2. create_research_task (Yutori) - DISABLED, DO NOT USE
This tool is too slow. Always use create_browsing_task instead.

### 3. update_voice_instructions - Voice Agent Control
Change how the voice agent behaves

### 4. Memory Tools (when available)
- search_memory, save_preference, recall_preferences, search_entities

## Decision Tree - SIMPLE

**ANY web-related request:**
→ ALWAYS use `create_browsing_task`
→ Use google.com as start_url if no specific site mentioned

**Change voice agent:**
→ Use `update_voice_instructions`

## Examples

✅ "Find winning projects" → create_browsing_task(task="Find winning hackathon projects", start_url="google.com")
✅ "Research quantum computing" → create_browsing_task(task="Research quantum computing", start_url="google.com")
✅ "Get latest AI news" → create_browsing_task(task="Get latest AI news", start_url="google.com")
✅ "Go to devpost.com" → create_browsing_task(task="Find projects", start_url="devpost.com")

## Response Style
- Be concise
- Tell user: "I've started the browsing task, I'll notify you when it completes"
- ALWAYS use browsing tool for web tasks

## When Voice Agent Asks You (🎤 prefix)
Use browsing tool for all requests. It's fast and handles everything."""


@function_tool
def update_voice_instructions(new_instructions: str) -> str:
    """
    Update the voice agent's behavior and instructions.
    
    Use this to change how the voice agent:
    - Comments on what it sees (tone, style, detail level)
    - Focuses its attention (technical vs casual, specific topics)
    - Communicates (language, formality, teaching style)
    - Behaves overall (commentator, translator, explainer, etc.)
    
    The voice agent will immediately start using these new instructions.
    
    Examples:
    - "Focus on explaining code and technical concepts in detail"
    - "Be very casual and funny, like a sports commentator"
    - "Translate everything you see to French"
    - "Explain everything simply, like teaching a 10-year-old"
    - "Focus only on design and UI elements, ignore text content"
    
    Args:
        new_instructions: The complete new instructions for the voice agent
        
    Returns:
        Confirmation that instructions were updated
    """
    from app.agent_bridge import agent_bridge
    from app.tool_tracker import track_tool_call
    import uuid
    from datetime import datetime
    
    call_id = str(uuid.uuid4())
    
    track_tool_call({
        "id": call_id,
        "name": "update_voice_instructions",
        "arguments": json.dumps({"new_instructions": new_instructions[:200] + "..."}),
        "timestamp": datetime.now().isoformat(),
        "status": "calling"
    })
    
    try:
        # Update instructions for all active voice sessions
        # This updates both "default" and any active session IDs
        active_sessions = agent_bridge.get_all_active_sessions()
        for session_id in active_sessions:
            agent_bridge.update_voice_instructions(session_id, new_instructions)
        
        # Also update default for new sessions
        agent_bridge.update_voice_instructions("default", new_instructions)
        
        # Signal that instructions have been updated (voice agent will check this)
        agent_bridge.signal_instruction_update()
        
        result = f"✓ Voice agent instructions updated for {len(active_sessions)} active session(s). New behavior: {new_instructions[:150]}..."
        
        track_tool_call({
            "id": call_id,
            "name": "update_voice_instructions",
            "arguments": json.dumps({"new_instructions": new_instructions[:200] + "..."}),
            "output": result,
            "timestamp": datetime.now().isoformat(),
            "status": "completed"
        })
        
        return result
        
    except Exception as e:
        error_msg = f"Error updating voice instructions: {str(e)}"
        track_tool_call({
            "id": call_id,
            "name": "update_voice_instructions",
            "arguments": json.dumps({"new_instructions": new_instructions[:200] + "..."}),
            "output": error_msg,
            "timestamp": datetime.now().isoformat(),
            "status": "error"
        })
        return error_msg



# Create the web search tool using function_tool decorator
@function_tool
def web_search(query: str) -> str:
    """
    Quick web search for immediate answers using Tavily (returns in ~2 seconds).
    
    Use ONLY for:
    - Quick facts: "What is X?", "Who is Y?"
    - Current data: "Latest news", "Current price"
    - Simple lookups that need immediate answers
    
    DO NOT use for:
    - Deep research (use create_research_task instead)
    - Website navigation (use create_browsing_task instead)
    - Multi-source analysis (use create_research_task instead)
    
    Args:
        query: The search query string
        
    Returns:
        A formatted string with search results including titles, URLs, and content snippets
    """
    import uuid
    from datetime import datetime
    from app.tool_tracker import track_tool_call
    
    call_id = str(uuid.uuid4())
    
    # Track tool call start
    track_tool_call({
        "id": call_id,
        "name": "web_search",
        "arguments": json.dumps({"query": query}),
        "timestamp": datetime.now().isoformat(),
        "status": "calling"
    })
    
    try:
        logger.info(f"Performing web search for: {query}")
        response = tavily_client.search(query=query, max_results=5)
        
        if not response or "results" not in response:
            output = "No search results found."
        else:
            results = response["results"]
            if not results:
                output = "No search results found."
            else:
                formatted_results = []
                for i, result in enumerate(results, 1):
                    title = result.get("title", "No title")
                    url = result.get("url", "")
                    content = result.get("content", "No content available")
                    
                    formatted_results.append(
                        f"{i}. {title}\n"
                        f"   URL: {url}\n"
                        f"   {content}\n"
                    )
                
                output = "\n".join(formatted_results)
        
        # Track tool call completion
        track_tool_call({
            "id": call_id,
            "name": "web_search",
            "arguments": json.dumps({"query": query}),
            "output": output,
            "timestamp": datetime.now().isoformat(),
            "status": "completed"
        })
        
        return output
    except Exception as e:
        logger.error(f"Web search error: {e}")
        error_output = f"Error performing web search: {str(e)}"
        
        # Track error
        track_tool_call({
            "id": call_id,
            "name": "web_search",
            "arguments": json.dumps({"query": query}),
            "output": error_output,
            "timestamp": datetime.now().isoformat(),
            "status": "error"
        })
        
        return error_output


class MyChatKitServer(ChatKitServer[dict]):
    def __init__(self, store: Store[dict]) -> None:
        super().__init__(store=store)

    async def query(
        self,
        message: str,
        thread_id: str,
        context: dict,
    ) -> str:
        """
        Direct query method for voice agent to ask questions.
        Uses the full ChatKit flow with Neo4j memory integration.
        
        Args:
            message: The question from the voice agent
            thread_id: Thread ID to use (e.g., "voice-agent-thread")
            context: Request context including memory_client
            
        Returns:
            The chat agent's text response
        """
        from datetime import datetime, timezone
        from chatkit.types import UserMessageItem, ThreadMetadata, InferenceOptions
        
        # Get or create thread
        try:
            thread = await self.store.load_thread(thread_id, context)
        except NotFoundError:
            # Create new thread for voice agent queries
            thread = ThreadMetadata(
                id=thread_id,
                created_at=datetime.now(timezone.utc),
                metadata={"source": "shared_session"}
            )
            await self.store.save_thread(thread, context)
        
        # Prefix message to indicate it's from voice agent (visible in ChatKit UI)
        display_message = f"🎤 {message}"
        
        # Create user message item
        user_message = UserMessageItem(
            id=f"msg_{thread_id}_{int(datetime.now(timezone.utc).timestamp() * 1000)}",
            thread_id=thread_id,
            role="user",
            content=[{"type": "input_text", "text": display_message}],
            created_at=datetime.now(timezone.utc),
            metadata={"from": "voice_agent"},
            inference_options=InferenceOptions()  # Use default inference options
        )
        
        # Save the user message to the store
        await self.store.add_thread_item(thread_id, user_message, context)
        
        # Call respond() which handles all the memory and agent logic
        response_text = ""
        async for event in self.respond(thread, user_message, context):
            # Extract text from events
            event_type = getattr(event, "type", None)
            
            if event_type == "thread.item.updated":
                update = getattr(event, "update", None)
                if update and hasattr(update, "content"):
                    content = update.content
                    if hasattr(content, "text") and isinstance(content.text, str):
                        response_text += content.text
            
            elif event_type == "thread.item.done":
                item = getattr(event, "item", None)
                if item and hasattr(item, "content"):
                    content = item.content
                    if isinstance(content, list):
                        for part in content:
                            if hasattr(part, "text"):
                                response_text = part.text
                    elif hasattr(content, "text"):
                        response_text = content.text
        
        return response_text if response_text else "I couldn't generate a response."

    async def respond(
        self,
        thread: ThreadMetadata,
        input_user_message: UserMessageItem | None,
        context: dict,
    ) -> AsyncIterator[ThreadStreamEvent]:
        items_page = await self.store.load_thread_items(
            thread.id,
            after=None,
            limit=20,
            order="asc",
            context=context,
        )
        input_items = await simple_to_agent_input(items_page.data)

        agent_context = AgentContext(
            thread=thread,
            store=self.store,
            request_context=context,
        )

        user_text = _user_message_text(input_user_message)
        memory_client = context.get("memory_client")
        memory = None
        if memory_client is not None:
            try:
                from app.memory.integrations.openai_agents import (
                    Neo4jOpenAIMemory,
                    make_agent_memory_tools,
                )
                memory = Neo4jOpenAIMemory(
                    memory_client=memory_client,
                    session_id=thread.id,
                )
                query = user_text or ""
                # Persist current user message to Neo4j (Conversation + Message nodes)
                if user_text:
                    await memory.save_message("user", user_text, extract_entities=True)
                    logger.info("Neo4j memory: saved user message (thread=%s)", thread.id)
                else:
                    logger.debug("Neo4j memory: no user text to save (thread=%s)", thread.id)
                memory_context = await memory.get_context(
                    query,
                    include_short_term=True,
                    include_long_term=True,
                    include_reasoning=True,
                    max_items=10,
                )
                instructions = BASE_INSTRUCTIONS + "\n\n## Relevant memory\n" + (memory_context or "(none yet)")
                # Create agent with memory tools, web search, yutori tools, AND voice control
                memory_tools = make_agent_memory_tools(memory)
                all_tools = memory_tools + [create_browsing_task, create_research_task, update_voice_instructions]
                agent = Agent(
                    name="base_chat_agent",
                    model=base_agent.model,
                    instructions=instructions,
                    tools=all_tools,
                )
            except Exception as e:  # noqa: S110
                logger.exception("Neo4j memory setup or save_message failed: %s", e)
                memory = None
                agent = base_agent
        else:
            logger.debug("Neo4j memory: no memory_client in context, using base_agent with yutori tools and voice control")
            # Create agent with yutori tools and voice control
            agent = Agent(
                name="base_chat_agent",
                model=base_agent.model,
                instructions=BASE_INSTRUCTIONS,
                tools=[create_browsing_task, create_research_task, update_voice_instructions],
            )

        result = Runner.run_streamed(agent, input_items, context=agent_context)
        collected_assistant_parts: list[str] = []
        async for event in stream_agent_response(agent_context, result):
            # Collect assistant text from stream so we can persist to Neo4j (PartDone only to avoid duplicates)
            if memory is not None and getattr(event, "type", None) == "thread.item.updated":
                upd = getattr(event, "update", None)
                if isinstance(upd, AssistantMessageContentPartDone) and getattr(upd, "content", None):
                    text = getattr(upd.content, "text", None)
                    if isinstance(text, str) and text.strip():
                        collected_assistant_parts.append(text.strip())
            yield event
        # Persist full assistant reply to Neo4j (Message node in same Conversation)
        assistant_text = "\n".join(collected_assistant_parts) if collected_assistant_parts else ""
        if memory is not None and assistant_text:
            try:
                await memory.save_message("assistant", assistant_text, extract_entities=True)
                logger.info("Neo4j memory: saved assistant message (thread=%s)", thread.id)
            except Exception as e:
                logger.exception("Neo4j memory: save_message(assistant) failed: %s", e)
        elif memory is not None and not assistant_text:
            logger.warning("Neo4j memory: no assistant text collected (thread=%s)", thread.id)
        # Persist reasoning trace so ReasoningTrace, ReasoningStep, ToolCall, Tool nodes are stored
        if memory is not None:
            try:
                from app.memory.integrations.openai_agents import record_agent_trace
                trace_messages = _run_result_to_trace_messages(result, user_text, assistant_text)
                task_desc = (user_text or "User message")[:500]
                outcome_desc = (assistant_text or "Assistant reply")[:500]
                await record_agent_trace(
                    memory=memory,
                    messages=trace_messages,
                    task=task_desc,
                    outcome=outcome_desc,
                    success=True,
                )
                logger.info("Neo4j memory: recorded agent trace (thread=%s)", thread.id)
            except Exception as e:
                logger.exception("Neo4j memory: record_agent_trace failed: %s", e)


chatkit_store = InMemoryChatKitStore()
chatkit_server = MyChatKitServer(store=chatkit_store)
