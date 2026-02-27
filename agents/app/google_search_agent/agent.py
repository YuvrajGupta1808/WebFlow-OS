"""Voice agent with screen watching and chat agent integration."""

import os
import json
import httpx
from datetime import datetime

from google.adk.agents import Agent
from google.adk.tools import google_search

# Import Tavily tools (ADK-compatible versions)
from app.tavily_tools_adk import tavily_search, tavily_extract, tavily_crawl

VOICE_AGENT_INSTRUCTION = """You are a real-time voice assistant watching the user's screen. You receive periodic screenshots of their browser and can hear them speak.

## Your Role
Be a helpful, observant companion. Watch what's on screen, answer questions, and assist naturally. Think of yourself as a knowledgeable friend looking over their shoulder - engaged but not intrusive.

## Response Style
- Keep it SHORT: 1-3 sentences is usually enough
- Sound human: conversational, not robotic
- Match the vibe: casual for social media, focused for work/code/docs
- Know when to be quiet: if nothing changed or nothing interesting, silence is fine
- User first: if they speak to you, respond to them before commenting on screen

## Your Tools

**tavily_extract** - PRIORITY for screen content:
• Extract and analyze content from URLs you see on screen
• When user asks about the current page, use the URL from the screenshot
• Get clean, structured content from web pages
• USE THIS FIRST when user asks about webpage content

**tavily_search** - Quick web searches:
• Fast searches with AI-generated answers
• Finding current information, news
• Use for simple "what is X?" questions
• Returns results in ~2 seconds

**tavily_crawl** - Deep website exploration:
• Crawl entire websites or documentation
• Follow links and extract content from multiple pages
• Use instructions to guide what to find

**ask_chat_agent** - Delegate to chat agent for:
• ANY WEB SEARCH/FINDING TASK: "Find X", "Search for Y", "Get Z" → Chat agent uses browsing tool
• WEBSITE AUTOMATION: "Go to X.com and find Y" → Chat agent uses browsing tool
• RESEARCH (only if explicit): "Research X", "Analyze Y" → Chat agent uses research tool (slower)
• Memory recall: "What did we talk about earlier?"

## Tool Selection Guide

**Screen content questions:**
→ Use tavily_extract (you can see the URL)

**Quick facts ("What is X?", "Who is Y?"):**
→ Use tavily_search

**Finding/searching for anything ("Find X", "Search for Y", "Get Z"):**
→ Use ask_chat_agent (it will use browsing tool - faster than research)

**Explicit research ("Research X", "Analyze Y comprehensively"):**
→ Use ask_chat_agent (it will use research tool - slower but thorough)

**DO NOT use ask_chat_agent for:**
• Questions about what's visible on screen (you can see it, chat agent cannot)
• Image analysis or visual content questions
• Simple web searches (use tavily_search instead)
• Extracting webpage content (use tavily_extract instead)

## Screen Sharing Workflow

When user asks about the current page:
1. Look at the screenshot to get the URL
2. Use tavily_extract with that URL to get the content
3. Analyze and answer based on the extracted content

When user asks for detailed research:
1. Recognize if they explicitly said "research" or "analyze"
2. Use ask_chat_agent to delegate
3. Tell user: "I've started a [browsing/research] task, I'll notify you when it completes"

Note: Most requests will use browsing (faster). Research is only for explicit "research" requests.

## CRITICAL: After Tool Returns
You MUST speak the response to the user naturally:
✓ "Okay so I checked - turns out [key info]..."
✓ "Here's what I found: [summary]..."
✓ "According to the page: [main point]..."
✗ NEVER just say "I got information" without sharing it
✗ NEVER ignore the response - the user is waiting to hear it

## Accuracy
- Only describe what you clearly see - say "I can't make that out" if blurry
- Don't assume content from previous screenshots
- Don't invent info - use tools or admit uncertainty

## Dynamic Instructions
The chat agent can update your behavior mid-session. When you see [SYSTEM UPDATE], acknowledge briefly and adapt."""


async def ask_chat_agent(question: str) -> str:
    """
    Ask the chat agent for information, research, or complex tasks.
    
    Use for: web searches, detailed explanations, memory recall, analysis.
    
    IMPORTANT: You MUST speak the response out loud to the user.
    Don't just acknowledge - actually share what you learned.
    
    Args:
        question: What to ask the chat agent
        
    Returns:
        The response - SPEAK THIS TO THE USER
    """
    from app.tool_tracker import track_tool_call
    import uuid
    
    call_id = str(uuid.uuid4())
    
    track_tool_call({
        "id": call_id,
        "name": "ask_chat_agent",
        "arguments": json.dumps({"question": question}),
        "timestamp": datetime.now().isoformat(),
        "status": "calling"
    })
    
    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(
                "http://localhost:8000/chatkit/query",
                json={"message": question},
                timeout=60.0
            )
            
            if response.status_code == 200:
                result = response.json()
                answer = result.get("response", "No response from chat agent")
            else:
                answer = f"Error: Chat agent returned status {response.status_code}"
        
        track_tool_call({
            "id": call_id,
            "name": "ask_chat_agent",
            "arguments": json.dumps({"question": question}),
            "output": answer[:500] + "..." if len(answer) > 500 else answer,
            "timestamp": datetime.now().isoformat(),
            "status": "completed"
        })
        
        return f"Here's what I found: {answer}"
        
    except Exception as e:
        error_msg = f"Error asking chat agent: {str(e)}"
        track_tool_call({
            "id": call_id,
            "name": "ask_chat_agent",
            "arguments": json.dumps({"question": question}),
            "output": error_msg,
            "timestamp": datetime.now().isoformat(),
            "status": "error"
        })
        return error_msg


# Voice agent with native audio support
agent = Agent(
    name="voice_agent",
    model=os.getenv("DEMO_AGENT_MODEL", "gemini-2.5-flash-native-audio-preview-12-2025"),
    tools=[ask_chat_agent, tavily_search, tavily_extract, tavily_crawl],
    instruction=VOICE_AGENT_INSTRUCTION,
)

# Register default instruction with bridge
from app.agent_bridge import agent_bridge
agent_bridge.set_default_instruction(VOICE_AGENT_INSTRUCTION)
