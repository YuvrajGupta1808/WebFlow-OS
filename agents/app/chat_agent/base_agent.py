"""
Base text-only chat agent built with the OpenAI Agents SDK.

This fallback agent is **stateless** with respect to Neo4j. All graph-based
memory (Conversation, Message, Entity, Preference, ReasoningTrace, etc.) is
handled by the neo4j-agent-memory integration in the ChatKit server when a
MemoryClient is available.
"""

from openai import OpenAI
from agents import Agent
from app.chat_agent.n1_browser_agent import browse_with_n1

# Shared OpenAI client (Agents SDK uses this under the hood)
client = OpenAI()


base_agent = Agent(
    name="base_chat_agent",
    model="gpt-4.1-mini",
    instructions=(
        "You are a concise, helpful text-only assistant with browser automation capabilities.\n\n"
        "When a Neo4j Agent Memory client is available, the ChatKit server wraps you "
        "with memory tools (search_memory, save_preference, recall_preferences, "
        "search_entities) and passes additional context. In this fallback mode, do not "
        "assume any persistent memory—answer based only on the messages you see.\n\n"
        "You have access to the n1 browser agent which can control a browser by analyzing "
        "screenshots and predicting actions (clicks, typing, scrolling, navigation). "
        "Use this when users ask you to perform browser tasks or interact with web pages.\n\n"
        "If you are unsure about something, say so instead of making it up."
    ),
    tools=[browse_with_n1],
)

