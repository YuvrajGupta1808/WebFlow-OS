"""Global tool call tracker for monitoring agent tool usage."""

import asyncio
from collections import deque
from typing import Dict, Any

# Global tool call storage
tool_call_queue = deque(maxlen=100)
tool_call_subscribers = []


def track_tool_call(tool_data: Dict[str, Any]) -> None:
    """Add a tool call to the queue and notify all subscribers."""
    tool_call_queue.append(tool_data)
    
    # Notify all subscribers (non-blocking)
    for subscriber in tool_call_subscribers[:]:  # Copy list to avoid modification during iteration
        try:
            subscriber.put_nowait(tool_data)
        except Exception:
            pass  # Ignore errors from individual subscribers
