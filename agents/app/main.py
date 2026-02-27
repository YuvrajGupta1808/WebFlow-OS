"""FastAPI application for real-time streaming over WebSocket."""

import asyncio
import base64
import json
import logging
import os
import warnings
from datetime import datetime
from pathlib import Path
from collections import deque

from contextlib import asynccontextmanager
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from google.adk.agents.live_request_queue import LiveRequestQueue
from google.adk.agents.run_config import RunConfig, StreamingMode
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types
from openai import OpenAI
from sse_starlette.sse import EventSourceResponse

# Load environment variables from .env file BEFORE importing agent
load_dotenv(Path(__file__).parent / ".env")

# Import agent after loading environment variables
# pylint: disable=wrong-import-position
from app.google_search_agent import agent  # noqa: E402
from app.chatkit_integration import chatkit_server  # noqa: E402
from app.tool_tracker import tool_call_queue, tool_call_subscribers  # noqa: E402
from app.velma_stt_service import velma_stt_service  # noqa: E402

# Configure logging
logging.basicConfig(
    level=logging.DEBUG,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)

openai_client = OpenAI()

# Suppress Pydantic serialization warnings
warnings.filterwarnings("ignore", category=UserWarning, module="pydantic")

APP_NAME = "realtime-commentary"

# Global session ID - persists until server restart
import uuid
CURRENT_SESSION_ID = f"session-{uuid.uuid4().hex[:8]}"
logger.info(f"Server session initialized: {CURRENT_SESSION_ID}")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup: create full MemoryClient when available (neo4j-agent-memory)."""
    try:
        from app.memory.agent_client import is_agent_memory_available, create_agent_memory_client
        if is_agent_memory_available():
            app.state.memory_client = await create_agent_memory_client()
            logger.info("Neo4j Agent Memory client connected (full schema: Conversation, Message, Entity, Preference, Fact, ReasoningTrace, etc.).")
        else:
            app.state.memory_client = None
    except Exception as e:  # pylint: disable=broad-except
        logger.warning("Neo4j Agent Memory client skipped: %s", e)
        app.state.memory_client = None
    
    # Start browser service
    try:
        from app.browser_service import browser_service
        logger.info("Browser service available (will start on first use)")
        app.state.browser_service = browser_service
    except Exception as e:  # pylint: disable=broad-except
        logger.warning("Browser service initialization failed: %s", e)
        app.state.browser_service = None
    
    # Skip Velma connection test at startup to avoid rate limiting
    # Connection will be established when voice session starts
    logger.info("=" * 60)
    logger.info("VELMA-2 STT STARTUP CHECK")
    logger.info("=" * 60)
    if velma_stt_service.api_key:
        logger.info(f"[Velma] API Key configured: {velma_stt_service.api_key[:10]}...{velma_stt_service.api_key[-4:]}")
        logger.info("[Velma] ✓ Emotion detection is ENABLED (will connect on voice session start)")
    else:
        logger.warning("[Velma] VELMA_API_KEY not configured")
        logger.warning("[Velma] Emotion detection is DISABLED")
    logger.info("=" * 60)

    yield

    # Cleanup
    if getattr(app.state, "memory_client", None) is not None:
        try:
            await app.state.memory_client.close()
        except Exception as e:  # pylint: disable=broad-except
            logger.warning("Neo4j Agent Memory client close: %s", e)
    
    if getattr(app.state, "browser_service", None) is not None:
        try:
            await app.state.browser_service.stop()
            logger.info("Browser service stopped")
        except Exception as e:  # pylint: disable=broad-except
            logger.warning("Browser service close: %s", e)


# ========================================
# Phase 1: Application Initialization (once at startup)
# ========================================

app = FastAPI(lifespan=lifespan)

# Allow the Vite dev server (and local origins) to call /chatkit (preflight OPTIONS).
# Without this, the browser will send OPTIONS /chatkit and FastAPI will return 405.
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:5174",
        "http://127.0.0.1:5174",
        "http://localhost:8000",
        "http://127.0.0.1:8000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# React app build output (frontend/dist). No static folder.
frontend_dist = Path(__file__).parent / "frontend" / "dist"
if frontend_dist.exists():
    app.mount("/assets", StaticFiles(directory=frontend_dist / "assets"), name="assets")
    js_dir = frontend_dist / "js"
    if js_dir.is_dir():
        app.mount("/js", StaticFiles(directory=js_dir), name="js")

# Define your session service
session_service = InMemorySessionService()

# Define your runner
runner = Runner(app_name=APP_NAME, agent=agent, session_service=session_service)

# ========================================
# HTTP Endpoints
# ========================================


@app.get("/session")
async def get_session():
    """Get the current server session ID. Persists until server restart."""
    return JSONResponse({"session_id": CURRENT_SESSION_ID})


@app.post("/voice/instructions")
async def update_voice_instructions_endpoint(request: Request):
    """Update voice agent instructions directly (for emotion-based updates)."""
    from app.agent_bridge import agent_bridge
    from app.tool_tracker import track_tool_call
    import uuid
    
    try:
        body = await request.json()
        new_instructions = body.get("instructions", "")
        
        if not new_instructions:
            return JSONResponse({"error": "No instructions provided"}, status_code=400)
        
        call_id = str(uuid.uuid4())
        
        # Track the tool call
        track_tool_call({
            "id": call_id,
            "name": "emotion_instruction_update",
            "arguments": json.dumps({"instructions": new_instructions[:200] + "..."}),
            "timestamp": datetime.now().isoformat(),
            "status": "calling"
        })
        
        # Update instructions for all active voice sessions
        active_sessions = agent_bridge.get_all_active_sessions()
        for session_id in active_sessions:
            agent_bridge.update_voice_instructions(session_id, new_instructions)
        
        # Also update default for new sessions
        agent_bridge.update_voice_instructions("default", new_instructions)
        
        # Signal that instructions have been updated
        agent_bridge.signal_instruction_update()
        
        result = f"Updated {len(active_sessions)} active session(s)"
        
        track_tool_call({
            "id": call_id,
            "name": "emotion_instruction_update",
            "arguments": json.dumps({"instructions": new_instructions[:200] + "..."}),
            "output": result,
            "timestamp": datetime.now().isoformat(),
            "status": "completed"
        })
        
        logger.info(f"[Emotion Update] {result}: {new_instructions[:100]}...")
        
        return JSONResponse({
            "success": True,
            "sessions_updated": len(active_sessions),
            "message": result
        })
        
    except Exception as e:
        logger.error(f"[Emotion Update] Error: {e}")
        return JSONResponse({"error": str(e)}, status_code=500)


@app.get("/browser/status")
async def get_browser_status(request: Request):
    """Get the current browser automation status."""
    browser_service = getattr(request.app.state, "browser_service", None)
    
    if browser_service is None:
        return JSONResponse({
            "available": False,
            "error": "Browser service not initialized"
        })
    
    try:
        state = await browser_service.get_current_state()
        return JSONResponse({
            "available": True,
            **state
        })
    except Exception as e:
        return JSONResponse({
            "available": False,
            "error": str(e)
        })


@app.get("/yutori/tasks")
async def get_yutori_tasks():
    """Get all Yutori browsing and research tasks."""
    from app.yutori_task_store import yutori_task_store
    return JSONResponse({"tasks": yutori_task_store.get_all_tasks()})


@app.get("/yutori/task/{task_type}/{task_id}")
async def get_yutori_task_status(task_type: str, task_id: str):
    """Get the status of a Yutori browsing or research task."""
    import httpx
    
    yutori_api_key = os.getenv("YUTORI_API_KEY")
    
    if not yutori_api_key:
        return JSONResponse({"error": "YUTORI_API_KEY not configured"}, status_code=500)
    
    if task_type not in ["browsing", "research"]:
        return JSONResponse({"error": "Invalid task_type. Must be 'browsing' or 'research'"}, status_code=400)
    
    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"https://api.yutori.com/v1/{task_type}/tasks/{task_id}",
                headers={"X-API-Key": yutori_api_key},
                timeout=30.0
            )
            
            if response.status_code == 200:
                return JSONResponse(response.json())
            else:
                return JSONResponse(
                    {"error": f"API error: {response.status_code}", "details": response.text},
                    status_code=response.status_code
                )
    except Exception as e:
        return JSONResponse({"error": str(e)}, status_code=500)


@app.get("/graph")
async def get_graph(request: Request):
    """
    Get the context graph from Neo4j for the current session.
    Returns nodes and relationships for visualization.
    """
    memory_client = getattr(request.app.state, "memory_client", None)
    
    if memory_client is None:
        return JSONResponse({
            "nodes": [],
            "relationships": [],
            "error": "Neo4j memory not connected"
        })
    
    try:
        # The MemoryClient has _long_term which should have the driver
        driver = None
        database = "neo4j"
        
        # Try to get driver from _long_term or _client
        if hasattr(memory_client, '_long_term') and memory_client._long_term:
            lt = memory_client._long_term
            if hasattr(lt, '_driver'):
                driver = lt._driver
            elif hasattr(lt, 'driver'):
                driver = lt.driver
            elif hasattr(lt, '_neo4j'):
                driver = lt._neo4j
        
        if driver is None and hasattr(memory_client, '_client') and memory_client._client:
            client = memory_client._client
            if hasattr(client, '_driver'):
                driver = client._driver
            elif hasattr(client, 'driver'):
                driver = client.driver
                
        if driver is None and hasattr(memory_client, '_reasoning') and memory_client._reasoning:
            reasoning = memory_client._reasoning
            if hasattr(reasoning, '_driver'):
                driver = reasoning._driver
            elif hasattr(reasoning, 'driver'):
                driver = reasoning.driver
        
        # Get database name from settings
        if hasattr(memory_client, '_settings') and memory_client._settings:
            if hasattr(memory_client._settings, 'neo4j') and memory_client._settings.neo4j:
                database = memory_client._settings.neo4j.database or "neo4j"
            
        if driver is None:
            lt_attrs = []
            if hasattr(memory_client, '_long_term') and memory_client._long_term:
                lt_attrs = [a for a in dir(memory_client._long_term) if not a.startswith('__')][:15]
            return JSONResponse({
                "nodes": [],
                "relationships": [],
                "error": f"Could not find driver. _long_term attrs: {lt_attrs}"
            })
        
        async with driver.session(database=database) as session:
            # Get nodes and relationships for current session only
            result = await session.run("""
                MATCH (c:Conversation)
                WHERE c.session_id = $session_id
                OPTIONAL MATCH (c)-[r1]-(n1)
                OPTIONAL MATCH (n1)-[r2]-(n2)
                WITH c, collect(DISTINCT n1) + collect(DISTINCT n2) AS connected
                UNWIND [c] + connected AS n
                WITH DISTINCT n
                WHERE n IS NOT NULL
                OPTIONAL MATCH (n)-[r]->(m)
                RETURN DISTINCT n, r, m
                LIMIT 150
            """, {"session_id": CURRENT_SESSION_ID})
            
            records = await result.data()
            
            nodes = {}
            relationships = []
            
            def safe_props(obj):
                """Safely extract properties from a Neo4j node/relationship."""
                if obj is None:
                    return {}
                try:
                    # Try items() method first (neo4j Node objects)
                    if hasattr(obj, 'items'):
                        props = {}
                        for k, v in obj.items():
                            if isinstance(v, (bytes, bytearray)):
                                props[k] = f"<binary {len(v)} bytes>"
                            elif isinstance(v, str) and len(v) > 500:
                                props[k] = v[:500] + "..."
                            elif isinstance(v, list) and len(v) > 10:
                                props[k] = f"<list with {len(v)} items>"
                            elif hasattr(v, 'isoformat'):  # DateTime objects
                                props[k] = v.isoformat()
                            elif hasattr(v, '__str__') and not isinstance(v, (str, int, float, bool, list, dict, type(None))):
                                props[k] = str(v)
                            else:
                                props[k] = v
                        return props
                    # Fallback to _properties
                    if hasattr(obj, '_properties'):
                        return dict(obj._properties)
                    return {}
                except Exception:
                    return {}
            
            def get_node_id(node):
                if hasattr(node, 'element_id'):
                    return str(node.element_id)
                elif hasattr(node, 'id'):
                    return str(node.id)
                return str(id(node))
            
            def get_labels(node):
                if hasattr(node, 'labels'):
                    return list(node.labels)
                return []
            
            for record in records:
                if record.get("n"):
                    node = record["n"]
                    node_id = get_node_id(node)
                    if node_id not in nodes:
                        nodes[node_id] = {
                            "id": node_id,
                            "labels": get_labels(node),
                            "properties": safe_props(node)
                        }
                
                if record.get("m"):
                    node = record["m"]
                    node_id = get_node_id(node)
                    if node_id not in nodes:
                        nodes[node_id] = {
                            "id": node_id,
                            "labels": get_labels(node),
                            "properties": safe_props(node)
                        }
                
                if record.get("r") and record.get("n") and record.get("m"):
                    rel = record["r"]
                    start_id = get_node_id(record["n"])
                    end_id = get_node_id(record["m"])
                    rel_id = get_node_id(rel)
                    rel_type = rel.type if hasattr(rel, 'type') else "RELATED"
                    
                    relationships.append({
                        "id": rel_id,
                        "type": rel_type,
                        "startNodeId": start_id,
                        "endNodeId": end_id,
                        "properties": safe_props(rel)
                    })
            
            return JSONResponse({
                "nodes": list(nodes.values()),
                "relationships": relationships,
                "session_id": CURRENT_SESSION_ID
            })
            
    except Exception as e:
        logger.error(f"Error fetching graph: {e}", exc_info=True)
        return JSONResponse({
            "nodes": [],
            "relationships": [],
            "error": str(e)
        })


@app.get("/")
async def root():
    """Serve the React app index (frontend/dist)."""
    index = frontend_dist / "index.html"
    if index.exists():
        return FileResponse(index)
    return HTMLResponse(
        "<h1>React app not built</h1><p>Run: <code>cd agents/app/frontend && npm run build</code></p>",
        status_code=503,
    )


@app.post("/chatkit")
async def chatkit_endpoint(request: Request):
    """
    ChatKit endpoint that forwards requests to the ChatKit server.
    Passes memory_client in context when full Neo4j Agent Memory is connected.
    """
    body = await request.body()
    context = {}
    if getattr(request.app.state, "memory_client", None) is not None:
        context["memory_client"] = request.app.state.memory_client
    result = await chatkit_server.process(body, context=context)
    from chatkit.server import StreamingResult  # local import to avoid unused warning

    if isinstance(result, StreamingResult):
        return StreamingResponse(result, media_type="text/event-stream")
    return Response(content=result.json, media_type="application/json")


@app.post("/chatkit/query")
async def chatkit_query_endpoint(request: Request):
    """
    Query endpoint for voice agent to ask questions to chat agent.
    Uses ChatKit server with full Neo4j memory integration.
    Uses the global session ID that persists until server restart.
    """
    try:
        data = await request.json()
        message = data.get("message", "")
        
        if not message:
            return JSONResponse({"error": "No message provided"}, status_code=400)
        
        logger.info(f"Chat query (session={CURRENT_SESSION_ID}): {message}")
        
        # Use the global session ID
        thread_id = CURRENT_SESSION_ID
        
        # Prepare context with memory_client
        context = {}
        if getattr(request.app.state, "memory_client", None) is not None:
            context["memory_client"] = request.app.state.memory_client
            logger.info("Using Neo4j memory for chat query")
        
        # Call the ChatKit server's query method
        response_text = await chatkit_server.query(message, thread_id, context)
        
        logger.info(f"Chat agent response: {response_text[:200]}...")
        
        return JSONResponse({"response": response_text, "session_id": thread_id})
        
    except Exception as e:
        logger.error(f"Error in chatkit query: {e}", exc_info=True)
        return JSONResponse({"error": str(e)}, status_code=500)


@app.get("/tools/stream")
async def tools_stream(request: Request):
    """
    SSE endpoint for streaming tool calls to the frontend.
    """
    async def event_generator():
        try:
            # Send existing tool calls
            for tool_call in list(tool_call_queue):
                yield {
                    "event": "tool-call",
                    "data": json.dumps(tool_call)
                }
            
            # Keep connection alive and send new tool calls
            queue = asyncio.Queue()
            tool_call_subscribers.append(queue)
            
            try:
                while True:
                    tool_call = await queue.get()
                    yield {
                        "event": "tool-call",
                        "data": json.dumps(tool_call)
                    }
            finally:
                tool_call_subscribers.remove(queue)
        except asyncio.CancelledError:
            pass
    
    return EventSourceResponse(event_generator())


@app.get("/emotions/recent")
async def get_recent_emotions():
    """Get recent emotion detections from Velma-2 STT."""
    emotions = [
        {
            "emotion": item["emotion"],
            "speaker": item["speaker"],
            "timestamp": item["timestamp"].isoformat(),
            "text": item["text"]
        }
        for item in velma_stt_service.recent_emotions
    ]
    
    dominant = velma_stt_service.get_dominant_emotion()
    
    return JSONResponse({
        "recent_emotions": emotions,
        "dominant_emotion": dominant,
        "is_connected": velma_stt_service.is_connected
    })


@app.get("/emotions/status")
async def get_emotion_status():
    """Get Velma-2 STT connection status."""
    return JSONResponse({
        "connected": velma_stt_service.is_connected,
        "api_key_configured": velma_stt_service.api_key is not None,
        "recent_emotion_count": len(velma_stt_service.recent_emotions)
    })


# SPA fallback: serve index for client-side routes
@app.get("/{path:path}")
async def spa_fallback(path: str):
    """Let the React app handle client-side routes."""
    index = frontend_dist / "index.html"
    if index.exists():
        return FileResponse(index)
    raise HTTPException(status_code=404)


# ========================================
# WebSocket Endpoint
# ========================================


@app.websocket("/ws/{user_id}/{session_id}")
async def websocket_endpoint(
    websocket: WebSocket,
    user_id: str,
    session_id: str,
    proactivity: bool = False,
    affective_dialog: bool = False,
) -> None:
    """WebSocket endpoint for real-time streaming.

    Args:
        websocket: The WebSocket connection
        user_id: User identifier
        session_id: Session identifier
        proactivity: Enable proactive audio (native audio models only)
        affective_dialog: Enable affective dialog (native audio models only)
    """
    logger.debug(
        f"WebSocket connection request: user_id={user_id}, session_id={session_id}, "
        f"proactivity={proactivity}, affective_dialog={affective_dialog}"
    )
    await websocket.accept()
    logger.debug("WebSocket connection accepted")

    # ========================================
    # Phase 2: Session Initialization (once per streaming session)
    # ========================================

    # Automatically determine response modality based on model architecture
    # Native audio models (containing "native-audio" in name)
    # ONLY support AUDIO response modality.
    # Half-cascade models support both TEXT and AUDIO,
    # we default to TEXT for better performance.
    model_name = agent.model
    is_native_audio = "native-audio" in model_name.lower()

    if is_native_audio:
        # Native audio models require AUDIO response modality
        # with audio transcription
        response_modalities = ["AUDIO"]

        # Build RunConfig with optional proactivity and affective dialog
        # These features are only supported on native audio models
        run_config = RunConfig(
            streaming_mode=StreamingMode.BIDI,
            response_modalities=response_modalities,
            input_audio_transcription=types.AudioTranscriptionConfig(),
            output_audio_transcription=types.AudioTranscriptionConfig(),
            session_resumption=types.SessionResumptionConfig(),
            proactivity=(
                types.ProactivityConfig(proactive_audio=True)
                if proactivity
                else None
            ),
            enable_affective_dialog=affective_dialog
            if affective_dialog
            else None,
        )
        logger.debug(
            f"Native audio model detected: {model_name}, "
            f"using AUDIO response modality, "
            f"proactivity={proactivity}, affective_dialog={affective_dialog}"
        )
    else:
        # Half-cascade models support TEXT response modality
        # for faster performance
        response_modalities = ["TEXT"]
        run_config = RunConfig(
            streaming_mode=StreamingMode.BIDI,
            response_modalities=response_modalities,
            input_audio_transcription=None,
            output_audio_transcription=None,
            session_resumption=types.SessionResumptionConfig(),
        )
        logger.debug(
            f"Half-cascade model detected: {model_name}, "
            "using TEXT response modality"
        )
        # Warn if user tried to enable native-audio-only features
        if proactivity or affective_dialog:
            logger.warning(
                f"Proactivity and affective dialog are only supported on native "
                f"audio models. Current model: {model_name}. "
                f"These settings will be ignored."
            )
    logger.debug(f"RunConfig created: {run_config}")

    # Get or create session (handles both new sessions and reconnections)
    session = await session_service.get_session(
        app_name=APP_NAME, user_id=user_id, session_id=session_id
    )
    if not session:
        await session_service.create_session(
            app_name=APP_NAME, user_id=user_id, session_id=session_id
        )

    live_request_queue = LiveRequestQueue()

    # Register this voice session with the bridge
    from app.agent_bridge import agent_bridge
    agent_bridge.register_voice_session(session_id)
    
    # Track the last instruction update time we've seen
    last_seen_update = agent_bridge.get_last_update_time()
    
    # Connect to Velma-2 STT for emotion detection (singleton connection)
    velma_connected = False
    if velma_stt_service.api_key:
        logger.info(f"[Velma] ========== VELMA CONNECTION START ==========")
        logger.info(f"[Velma] API key found, attempting to connect for session {session_id}")
        
        # Register this session
        velma_stt_service.register_session(session_id)
        
        # Connect if not already connected
        velma_connected = await velma_stt_service.connect(
            speaker_diarization=True,
            emotion_signal=True,
            accent_signal=True,
            pii_phi_tagging=False
        )
        
        if velma_connected:
            logger.info(f"[Velma] ✓ Successfully connected for session {session_id}")
            logger.info(f"[Velma] Connection status: is_connected={velma_stt_service.is_connected}, ws={velma_stt_service.ws is not None}")
            
            # Set up emotion detection callback (only once)
            if not velma_stt_service.on_emotion_detected:
                async def on_emotion_detected(emotion: str, text: str, speaker: int):
                    """Handle detected emotions and update voice instructions using LLM."""
                    logger.info(f"[Emotion] Speaker {speaker}: {emotion} - '{text}'")
                    
                    # Process emotion and update instructions (with LLM and cooldown)
                    await velma_stt_service.process_emotion_and_update()
                
                velma_stt_service.on_emotion_detected = on_emotion_detected
                logger.info("[Velma] Emotion detection callback registered")
        else:
            logger.error(f"[Velma] ❌ Failed to connect to Velma-2 STT for session {session_id}")
        logger.info(f"[Velma] ========== VELMA CONNECTION END ==========")
    else:
        logger.warning("[Velma] VELMA_API_KEY not set - emotion detection disabled")

    # Check for custom instructions from chat agent
    custom_instructions = agent_bridge.get_voice_instructions(session_id)
    
    # Create agent with custom instructions if available
    if custom_instructions:
        logger.info(f"Using custom instructions for session {session_id}")
        from google.adk.agents import Agent as GeminiAgent
        custom_agent = GeminiAgent(
            name=agent.name,
            model=agent.model,
            tools=agent.tools,
            instruction=custom_instructions
        )
        # Create custom runner with modified agent
        from google.adk.runners import Runner as GeminiRunner
        custom_runner = GeminiRunner(
            app_name=APP_NAME,
            agent=custom_agent,
            session_service=session_service
        )
        active_runner = custom_runner
    else:
        active_runner = runner

    # ========================================
    # Phase 3: Active Session (concurrent bidirectional communication)
    # ========================================

    async def upstream_task() -> None:
        """Receives messages from WebSocket and sends to LiveRequestQueue."""
        nonlocal last_seen_update
        logger.debug("upstream_task started")
        try:
            while True:
                # Check for notifications from completed tasks (non-blocking)
                try:
                    notification = await agent_bridge.get_notification(session_id, timeout=0.01)
                    if notification:
                        logger.info(f"[VOICE] Received notification: {notification}")
                        content = types.Content(
                            parts=[types.Part(text=notification)]
                        )
                        live_request_queue.send_content(content)
                        logger.info(f"[VOICE] Sent notification to voice agent")
                except Exception as e:
                    logger.error(f"[VOICE] Error checking notification: {e}")
                
                # Check for instruction updates from chat agent
                current_update_time = agent_bridge.get_last_update_time()
                if current_update_time and current_update_time != last_seen_update:
                    last_seen_update = current_update_time
                    new_instructions = agent_bridge.get_voice_instructions(session_id)
                    if new_instructions:
                        logger.info(f"Instruction update detected for session {session_id}")
                        # Send instruction update as a system message to the agent
                        instruction_message = (
                            f"[SYSTEM UPDATE] Your instructions have been updated by the chat agent. "
                            f"Please follow these new instructions from now on:\n\n{new_instructions}\n\n"
                            f"Acknowledge this update briefly and continue with your new behavior."
                        )
                        content = types.Content(
                            parts=[types.Part(text=instruction_message)]
                        )
                        live_request_queue.send_content(content)
                        logger.info(f"Sent instruction update to voice agent")
                
                # Receive message from WebSocket (text or binary) with timeout
                try:
                    message = await asyncio.wait_for(websocket.receive(), timeout=0.5)
                except asyncio.TimeoutError:
                    # No message received, continue loop to check notifications
                    continue
                except RuntimeError as e:
                    # WebSocket disconnected
                    if "disconnect" in str(e).lower():
                        logger.info("WebSocket disconnected in upstream_task")
                        break
                    raise

                # Check for disconnect message
                if message.get("type") == "websocket.disconnect":
                    logger.info("Received disconnect message")
                    break

                # Handle binary frames (audio data)
                if "bytes" in message:
                    audio_data = message["bytes"]
                    logger.info(
                        f"[AUDIO] Received binary audio chunk: {len(audio_data)} bytes"
                    )

                    audio_blob = types.Blob(
                        mime_type="audio/pcm;rate=16000", data=audio_data
                    )
                    live_request_queue.send_realtime(audio_blob)
                    
                    # Also send to Velma-2 STT for emotion detection
                    if velma_connected:
                        # Double-check connection status
                        if velma_stt_service.is_connected and velma_stt_service.ws and not velma_stt_service.ws.closed:
                            await velma_stt_service.send_audio(audio_data)
                        else:
                            # Only log warning once
                            if not hasattr(upstream_task, '_velma_reconnect_attempted'):
                                logger.warning(f"[AUDIO] Velma connection lost! Attempting reconnect...")
                                reconnected = await velma_stt_service.connect()
                                if reconnected:
                                    logger.info("[AUDIO] ✓ Reconnected to Velma")
                                    await velma_stt_service.send_audio(audio_data)
                                else:
                                    logger.error("[AUDIO] ✗ Failed to reconnect to Velma")
                                upstream_task._velma_reconnect_attempted = True
                    else:
                        # Log once that Velma is not connected
                        if not hasattr(upstream_task, '_velma_not_connected_logged'):
                            logger.warning(f"[AUDIO] Velma not connected - emotion detection disabled for this session")
                            upstream_task._velma_not_connected_logged = True

                # Handle text frames (JSON messages)
                elif "text" in message:
                    text_data = message["text"]
                    logger.debug(f"Received text message: {text_data[:100]}...")

                    json_message = json.loads(text_data)

                    # Extract text from JSON and send to LiveRequestQueue
                    if json_message.get("type") == "text":
                        logger.debug(
                            f"Sending text content: {json_message['text']}"
                        )
                        content = types.Content(
                            parts=[types.Part(text=json_message["text"])]
                        )
                        live_request_queue.send_content(content)

                    # Handle image data (e.g. from camera)
                    elif json_message.get("type") == "image":
                        logger.debug("Received image data")

                        # Decode base64 image data
                        image_data = base64.b64decode(json_message["data"])
                        mime_type = json_message.get("mimeType", "image/jpeg")

                        logger.debug(
                            f"Sending image: {len(image_data)} bytes, "
                            f"type: {mime_type}"
                        )

                        # Send image as blob
                        image_blob = types.Blob(
                            mime_type=mime_type, data=image_data
                        )
                        live_request_queue.send_realtime(image_blob)

                    # Handle screenshot (browser view for commentator: text + image)
                    elif json_message.get("type") == "screenshot":
                        logger.debug("Received screenshot")

                        image_data = base64.b64decode(json_message["data"])
                        mime_type = json_message.get("mimeType", "image/jpeg")
                        caption = json_message.get(
                            "caption", "Current browser view for commentary."
                        )
                        url = json_message.get("url") or ""
                        title = json_message.get("title") or ""
                        if url or title:
                            prefix = "Page: "
                            parts = [p for p in [title.strip(), url.strip()] if p]
                            caption = prefix + " | ".join(parts) + ". " + caption

                        content = types.Content(
                            parts=[
                                types.Part(text=caption),
                                types.Part(
                                    inline_data=types.Blob(
                                        mime_type=mime_type, data=image_data
                                    )
                                ),
                            ]
                        )
                        live_request_queue.send_content(content)
                        logger.debug(
                            f"Sending screenshot: {len(image_data)} bytes"
                        )
        except WebSocketDisconnect:
            logger.info("WebSocket disconnected in upstream_task")
        except Exception as e:
            logger.error(f"Error in upstream_task: {e}", exc_info=True)

    async def downstream_task() -> None:
        """Receives Events from run_live() and sends to WebSocket."""
        logger.debug("downstream_task started, calling runner.run_live()")
        logger.debug(
            f"Starting run_live with user_id={user_id}, session_id={session_id}"
        )
        async for event in active_runner.run_live(
            user_id=user_id,
            session_id=session_id,
            live_request_queue=live_request_queue,
            run_config=run_config,
        ):
            event_json = event.model_dump_json(exclude_none=True, by_alias=True)
            logger.debug(f"[SERVER] Event: {event_json}")
            await websocket.send_text(event_json)
        logger.debug("run_live() generator completed")

    # Run both tasks concurrently
    # Exceptions from either task will propagate and cancel the other task
    try:
        logger.debug(
            "Starting asyncio.gather for upstream and downstream tasks"
        )
        await asyncio.gather(upstream_task(), downstream_task())
        logger.debug("asyncio.gather completed normally")
    except WebSocketDisconnect:
        logger.debug("Client disconnected normally")
    except Exception as e:
        logger.error(f"Unexpected error in streaming tasks: {e}", exc_info=True)
    finally:
        # ========================================
        # Phase 4: Session Termination
        # ========================================

        # Unregister from Velma-2 STT (will auto-disconnect if no sessions remain)
        if velma_connected:
            velma_stt_service.unregister_session(session_id)
            logger.debug(f"Unregistered session {session_id} from Velma-2 STT")

        # Unregister voice session from bridge
        agent_bridge.unregister_voice_session(session_id)
        logger.debug(f"Unregistered voice session {session_id}")

        # Always close the queue, even if exceptions occurred
        logger.debug("Closing live_request_queue")
        live_request_queue.close()
