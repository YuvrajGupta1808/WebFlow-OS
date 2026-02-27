"""
Yutori API tools for browsing and research tasks.
These tools run asynchronously and notify when complete.
"""

import os
import json
import logging
import asyncio
import httpx
from datetime import datetime
from agents import function_tool
from typing import Set

logger = logging.getLogger(__name__)

YUTORI_API_KEY = os.getenv("YUTORI_API_KEY")
YUTORI_BASE_URL = "https://api.yutori.com/v1"

# Keep track of background tasks to prevent garbage collection
_background_tasks: Set[asyncio.Task] = set()


async def notify_voice_agent(message: str):
    """Send a notification to all active voice agents via agent bridge."""
    try:
        from app.agent_bridge import agent_bridge
        logger.info(f"[NOTIFICATION] Attempting to send to voice agents: {message}")
        logger.info(f"[NOTIFICATION] Active sessions: {agent_bridge.get_all_active_sessions()}")
        await agent_bridge.send_notification_to_voice(message)
        logger.info(f"[NOTIFICATION] Successfully sent to voice agents: {message}")
    except Exception as e:
        logger.error(f"[NOTIFICATION] Failed to notify voice agent: {e}", exc_info=True)


async def poll_task_status(task_id: str, task_type: str):
    """Poll task status and notify when complete."""
    from app.tool_tracker import track_tool_call
    
    logger.info(f"Starting polling for {task_type} task {task_id}")
    
    max_polls = 60  # 5 minutes max (5 second intervals)
    poll_count = 0
    
    async with httpx.AsyncClient() as client:
        while poll_count < max_polls:
            try:
                logger.debug(f"Polling {task_type} task {task_id} (attempt {poll_count + 1}/{max_polls})")
                
                response = await client.get(
                    f"{YUTORI_BASE_URL}/{task_type}/tasks/{task_id}",
                    headers={"X-API-Key": YUTORI_API_KEY},
                    timeout=30.0
                )
                
                if response.status_code == 200:
                    data = response.json()
                    status = data.get("status")
                    
                    logger.info(f"{task_type} task {task_id} status: {status}")
                    
                    if status == "succeeded":
                        result = data.get("result") or data.get("structured_result")
                        
                        logger.info(f"{task_type} task {task_id} completed successfully!")
                        
                        # Update task store
                        from app.yutori_task_store import yutori_task_store
                        yutori_task_store.update_task_status(task_id, "succeeded", str(result))
                        
                        # Track completion
                        track_tool_call({
                            "id": task_id,
                            "name": f"{task_type}_task_complete",
                            "arguments": json.dumps({"task_id": task_id}),
                            "output": json.dumps(result) if isinstance(result, (dict, list)) else str(result),
                            "timestamp": datetime.now().isoformat(),
                            "status": "completed"
                        })
                        
                        # Notify voice agent with FULL result (no truncation)
                        if result:
                            result_str = str(result)
                            notification_msg = f"{task_type.title()} task completed! Here are the results:\n\n{result_str}"
                        else:
                            notification_msg = f"{task_type.title()} task completed but no result was returned."
                        
                        logger.info(f"Sending full notification ({len(notification_msg)} chars)")
                        await notify_voice_agent(notification_msg)
                        
                        return
                    
                    elif status == "failed":
                        logger.error(f"{task_type} task {task_id} failed")
                        
                        # Update task store
                        from app.yutori_task_store import yutori_task_store
                        yutori_task_store.update_task_status(task_id, "failed", "Task failed")
                        
                        await notify_voice_agent(f"{task_type.title()} task failed.")
                        return
                    
                    # Still running, continue polling
                    await asyncio.sleep(5)
                    poll_count += 1
                else:
                    logger.error(f"Error polling task {task_id}: HTTP {response.status_code}")
                    await asyncio.sleep(5)
                    poll_count += 1
                    
            except Exception as e:
                logger.error(f"Error polling task {task_id}: {e}", exc_info=True)
                await asyncio.sleep(5)
                poll_count += 1
        
        # Timeout
        logger.warning(f"{task_type} task {task_id} polling timeout after {max_polls} attempts")
        await notify_voice_agent(f"{task_type.title()} task is still running. Check status later.")


@function_tool
async def create_browsing_task(
    task: str,
    start_url: str,
    max_steps: int = 5
) -> str:
    """
    Launch a cloud browser to find and extract information from the web (FAST: 1-5 min).
    
    This is your PRIMARY tool for ANY web-related task. Use it for:
    - Finding information: "Find winning hackathon projects"
    - Searching: "Search for quantum computing papers"
    - Getting data: "Get latest AI news"
    - Navigating: "Go to devpost.com and find projects"
    - Extracting: "Get pricing from example.com"
    
    If no specific website mentioned, use google.com as start_url.
    
    DO NOT use create_research_task unless user explicitly says "research" or "analyze".
    
    Args:
        task: What to find or do (e.g., "Find winning hackathon projects")
        start_url: Website to start from (use google.com if unsure)
        max_steps: Maximum navigation steps (default: 5, keep low for speed)
        
    Returns:
        Immediate confirmation with task_id and view_url
    """
    logger.info(f"[YUTORI] create_browsing_task called: task={task}, start_url={start_url}, max_steps={max_steps}")
    from app.tool_tracker import track_tool_call
    import uuid
    
    call_id = str(uuid.uuid4())
    
    # Track tool call start
    track_tool_call({
        "id": call_id,
        "name": "create_browsing_task",
        "arguments": json.dumps({"task": task, "start_url": start_url, "max_steps": max_steps}),
        "timestamp": datetime.now().isoformat(),
        "status": "calling"
    })
    
    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{YUTORI_BASE_URL}/browsing/tasks",
                headers={
                    "X-API-Key": YUTORI_API_KEY,
                    "Content-Type": "application/json"
                },
                json={
                    "task": task,
                    "start_url": start_url,
                    "max_steps": min(max_steps, 100)
                },
                timeout=30.0
            )
            
            if response.status_code in [200, 202]:  # Accept both 200 and 202 (Accepted)
                data = response.json()
                task_id = data.get("task_id")
                view_url = data.get("view_url")
                status = data.get("status")
                
                logger.info(f"[YUTORI] Task created successfully: {task_id}, status: {status}")
                
                # Store browsing task
                from app.yutori_task_store import yutori_task_store
                logger.info(f"[YUTORI] Storing task {task_id} in task store")
                yutori_task_store.add_task(task_id, "browsing", task, start_url)
                logger.info(f"[YUTORI] Task {task_id} stored successfully")
                
                result_msg = json.dumps({
                    "success": True,
                    "task_id": task_id,
                    "view_url": view_url,
                    "status": status,
                    "message": "Browsing task started! I'll notify you when it completes."
                }, indent=2)
                
                track_tool_call({
                    "id": call_id,
                    "name": "create_browsing_task",
                    "arguments": json.dumps({"task": task, "start_url": start_url}),
                    "output": result_msg,
                    "timestamp": datetime.now().isoformat(),
                    "status": "completed"
                })
                
                # Start polling in background and keep reference
                task = asyncio.create_task(poll_task_status(task_id, "browsing"))
                _background_tasks.add(task)
                task.add_done_callback(_background_tasks.discard)
                logger.info(f"Started background polling for browsing task {task_id}")
                
                return result_msg
            else:
                error_msg = f"API error: {response.status_code} - {response.text}"
                track_tool_call({
                    "id": call_id,
                    "name": "create_browsing_task",
                    "arguments": json.dumps({"task": task, "start_url": start_url}),
                    "output": error_msg,
                    "timestamp": datetime.now().isoformat(),
                    "status": "error"
                })
                return json.dumps({"success": False, "error": error_msg})
                
    except Exception as e:
        error_msg = f"Failed to create browsing task: {str(e)}"
        track_tool_call({
            "id": call_id,
            "name": "create_browsing_task",
            "arguments": json.dumps({"task": task, "start_url": start_url}),
            "output": error_msg,
            "timestamp": datetime.now().isoformat(),
            "status": "error"
        })
        return json.dumps({"success": False, "error": error_msg})


@function_tool
async def create_research_task(
    query: str,
    user_timezone: str = "America/Los_Angeles"
) -> str:
    """
    Launch deep multi-source research (SLOW: 2-10 min). USE SPARINGLY.
    
    ONLY use when user EXPLICITLY requests:
    - "Research X" (explicit "research" keyword)
    - "Analyze Y comprehensively" (explicit "analyze" keyword)
    - "Give me a comprehensive report on Z"
    - "Compare multiple approaches to X with detailed analysis"
    
    DO NOT use for:
    - Simple searches (use create_browsing_task instead)
    - Finding information (use create_browsing_task instead)
    - Getting data (use create_browsing_task instead)
    - Any task that doesn't explicitly say "research" or "analyze"
    
    This tool is MUCH SLOWER than browsing. Default to browsing unless explicitly asked for research.
    
    Args:
        query: Research query (only when user explicitly asks for research)
        user_timezone: User's timezone (default: America/Los_Angeles)
        
    Returns:
        Immediate confirmation with task_id and view_url
    """
    from app.tool_tracker import track_tool_call
    import uuid
    
    call_id = str(uuid.uuid4())
    
    # Track tool call start
    track_tool_call({
        "id": call_id,
        "name": "create_research_task",
        "arguments": json.dumps({"query": query, "user_timezone": user_timezone}),
        "timestamp": datetime.now().isoformat(),
        "status": "calling"
    })
    
    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{YUTORI_BASE_URL}/research/tasks",
                headers={
                    "X-API-Key": YUTORI_API_KEY,
                    "Content-Type": "application/json"
                },
                json={
                    "query": query,
                    "user_timezone": user_timezone
                },
                timeout=30.0
            )
            
            if response.status_code in [200, 202]:  # Accept both 200 and 202 (Accepted)
                data = response.json()
                task_id = data.get("task_id")
                view_url = data.get("view_url")
                status = data.get("status")
                
                logger.info(f"[YUTORI] Research task created successfully: {task_id}, status: {status}")
                
                # Store research task
                from app.yutori_task_store import yutori_task_store
                logger.info(f"[YUTORI] Storing research task {task_id} in task store")
                yutori_task_store.add_task(task_id, "research", query, None)
                logger.info(f"[YUTORI] Research task {task_id} stored successfully")
                
                result_msg = json.dumps({
                    "success": True,
                    "task_id": task_id,
                    "view_url": view_url,
                    "status": status,
                    "message": "Research task started! I'll notify you when it completes."
                }, indent=2)
                
                track_tool_call({
                    "id": call_id,
                    "name": "create_research_task",
                    "arguments": json.dumps({"query": query}),
                    "output": result_msg,
                    "timestamp": datetime.now().isoformat(),
                    "status": "completed"
                })
                
                # Start polling in background and keep reference
                task = asyncio.create_task(poll_task_status(task_id, "research"))
                _background_tasks.add(task)
                task.add_done_callback(_background_tasks.discard)
                logger.info(f"Started background polling for research task {task_id}")
                
                return result_msg
            else:
                error_msg = f"API error: {response.status_code} - {response.text}"
                track_tool_call({
                    "id": call_id,
                    "name": "create_research_task",
                    "arguments": json.dumps({"query": query}),
                    "output": error_msg,
                    "timestamp": datetime.now().isoformat(),
                    "status": "error"
                })
                return json.dumps({"success": False, "error": error_msg})
                
    except Exception as e:
        error_msg = f"Failed to create research task: {str(e)}"
        track_tool_call({
            "id": call_id,
            "name": "create_research_task",
            "arguments": json.dumps({"query": query}),
            "output": error_msg,
            "timestamp": datetime.now().isoformat(),
            "status": "error"
        })
        return json.dumps({"success": False, "error": error_msg})
