# Agent Integration: Voice ↔ Chat Communication

## Overview

This implementation enables bidirectional communication between the Voice Agent (Gemini) and Chat Agent (GPT-4):

1. **Voice Agent → Chat Agent**: Voice agent can ask deep questions
2. **Chat Agent → Voice Agent**: Chat agent can control voice agent's behavior

---

## Architecture

```
┌─────────────────────────────────────────────┐
│         Agent Bridge (Shared State)          │
│  - Voice agent instructions (dynamic)        │
│  - Session management                        │
└─────────────────────────────────────────────┘
         ↑                           ↑
         │                           │
    ┌────┴────┐                 ┌───┴─────┐
    │  Voice  │                 │  Chat   │
    │  Agent  │                 │  Agent  │
    │ (Gemini)│                 │ (GPT-4) │
    └─────────┘                 └─────────┘
         │                           │
         │ Tools:                    │ Tools:
         │ - google_search           │ - web_search
         │ - ask_chat_agent          │ - search_memory
         │                           │ - update_voice_instructions
         └───────────────────────────┘
```

---

## Tools

### 1. `ask_chat_agent(question: str)` - Voice Agent Tool

**Purpose**: Voice agent asks chat agent for detailed information

**When to use**:
- Need web search for current information
- Complex reasoning or analysis required
- Memory recall from previous conversations
- In-depth research on a topic

**Example**:
```
User (voice): "What's the latest news about AI?"
Voice Agent: [calls ask_chat_agent("What's the latest news about AI?")]
Chat Agent: [uses web_search, returns results]
Voice Agent: "According to recent news..."
```

**Visible in**: Tools Panel with 💬 icon

---

### 2. `update_voice_instructions(new_instructions: str)` - Chat Agent Tool

**Purpose**: Chat agent controls voice agent's behavior

**When to use**:
- Change voice agent's tone or style
- Modify focus (technical vs casual)
- Change language or communication style
- Switch modes (commentator, translator, explainer)

**Examples**:
```
User (chat): "Make the voice agent explain things simply"
Chat Agent: [calls update_voice_instructions("Explain everything in simple terms, like teaching a beginner")]
Voice Agent: *immediately starts using simpler language*
```

```
User (chat): "Voice agent should focus on code only"
Chat Agent: [calls update_voice_instructions("Focus only on code and technical details, ignore other content")]
Voice Agent: *now only comments on code*
```

**Visible in**: Tools Panel with 🎯 icon

---

## Usage Examples

### Example 1: Voice Agent Needs Deep Info
```
User (voice): "Tell me about quantum computing"
Voice Agent: *realizes this needs detailed info*
Voice Agent: [calls ask_chat_agent("Explain quantum computing in detail")]
Chat Agent: [uses web_search, provides comprehensive answer]
Voice Agent: "Quantum computing is..."
```

### Example 2: Chat Agent Changes Voice Behavior
```
User (chat): "Make the voice agent translate to Spanish"
Chat Agent: [calls update_voice_instructions("Translate everything you see and hear to Spanish")]
Voice Agent: *starts translating to Spanish*
```

### Example 3: Dynamic Mode Switching
```
User (chat): "Switch voice agent to teacher mode"
Chat Agent: [calls update_voice_instructions("Act as a patient teacher, explain concepts step by step with examples")]
Voice Agent: *becomes more educational*
```

---

## Implementation Details

### Files Modified

1. **`agents/app/agent_bridge.py`** (NEW)
   - Manages shared state between agents
   - Stores dynamic voice instructions
   - Session management

2. **`agents/app/google_search_agent/agent.py`**
   - Added `ask_chat_agent` tool
   - Integrated with agent_bridge

3. **`agents/app/chatkit_integration/server.py`**
   - Added `update_voice_instructions` tool
   - Updated BASE_INSTRUCTIONS

4. **`agents/app/main.py`**
   - Added `/chatkit/query` endpoint for voice agent
   - Dynamic instruction injection in WebSocket
   - Creates custom runner when instructions change

5. **`agents/app/frontend/src/components/ToolsPanel.jsx`**
   - Added icons for new tools (💬, 🎯)

---

## How It Works

### Voice Agent Asking Chat Agent

1. Voice agent encounters question needing deep info
2. Calls `ask_chat_agent(question)`
3. HTTP POST to `/chatkit/query` endpoint
4. Chat agent processes question (can use web_search, memory, etc.)
5. Response returned to voice agent
6. Voice agent incorporates answer into commentary
7. Tool call visible in Tools Panel

### Chat Agent Controlling Voice Agent

1. User asks chat agent to change voice behavior
2. Chat agent calls `update_voice_instructions(new_instructions)`
3. Instructions stored in `agent_bridge`
4. Next WebSocket connection checks for custom instructions
5. Creates new agent with custom instructions
6. Voice agent immediately uses new behavior
7. Tool call visible in Tools Panel

---

## Testing

### Test Voice → Chat
1. Start voice agent (WebSocket)
2. Say: "What's the weather in Tokyo?"
3. Voice agent should call `ask_chat_agent`
4. See tool call in Tools Panel
5. Hear voice agent relay the answer

### Test Chat → Voice
1. Open ChatKit panel
2. Type: "Make the voice agent very casual and funny"
3. Chat agent should call `update_voice_instructions`
4. See tool call in Tools Panel
5. Voice agent should change tone immediately

---

## Future Enhancements

1. **Session-specific instructions**: Target specific voice sessions
2. **Instruction presets**: Quick templates (teacher, translator, etc.)
3. **Instruction history**: Track changes over time
4. **Voice → Chat context**: Share screen context with chat agent
5. **Bidirectional memory**: Shared Neo4j memory between agents

---

## Troubleshooting

**Voice agent not asking chat agent**:
- Check `/chatkit/query` endpoint is accessible
- Verify `ask_chat_agent` tool is in agent.tools
- Check Tools Panel for error status

**Instructions not updating**:
- Verify `agent_bridge` is imported correctly
- Check WebSocket reconnection (instructions apply on new connection)
- Look for custom_instructions in logs

**Tools not showing in panel**:
- Verify `tool_tracker.track_tool_call()` is called
- Check SSE connection to `/tools/stream`
- Look for errors in browser console
