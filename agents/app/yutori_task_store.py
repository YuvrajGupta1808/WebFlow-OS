"""
Store for tracking Yutori browsing and research tasks.
"""

from typing import Dict, List, Any
from datetime import datetime
from collections import deque


class YutoriTaskStore:
    """In-memory store for Yutori task results."""
    
    def __init__(self, max_tasks: int = 50):
        self.tasks: Dict[str, Dict[str, Any]] = {}
        self.task_order: deque = deque(maxlen=max_tasks)
    
    def add_task(self, task_id: str, task_type: str, task: str, start_url: str = None):
        """Add a new task to the store."""
        self.tasks[task_id] = {
            "task_id": task_id,
            "task_type": task_type,
            "task": task,
            "start_url": start_url,
            "status": "queued",
            "result": None,
            "created_at": datetime.now().isoformat(),
            "completed_at": None
        }
        self.task_order.append(task_id)
    
    def update_task_status(self, task_id: str, status: str, result: str = None):
        """Update task status and result."""
        if task_id in self.tasks:
            self.tasks[task_id]["status"] = status
            if result:
                self.tasks[task_id]["result"] = result
            if status in ["succeeded", "failed"]:
                self.tasks[task_id]["completed_at"] = datetime.now().isoformat()
    
    def get_all_tasks(self) -> List[Dict[str, Any]]:
        """Get all tasks in reverse chronological order."""
        return [self.tasks[task_id] for task_id in reversed(self.task_order) if task_id in self.tasks]
    
    def get_task(self, task_id: str) -> Dict[str, Any]:
        """Get a specific task."""
        return self.tasks.get(task_id)


# Global task store
yutori_task_store = YutoriTaskStore()
