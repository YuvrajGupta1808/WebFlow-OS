"""Bridge for communication between voice and chat agents."""

import asyncio
from typing import Optional, Dict, Set, Callable, List
from datetime import datetime


class AgentBridge:
    """Manages communication between voice and chat agents."""
    
    def __init__(self):
        # Store voice agent instructions (can be updated by chat agent)
        self.voice_instructions: Dict[str, str] = {}  # session_id -> instruction
        
        # Store default instruction
        self.default_instruction: Optional[str] = None
        
        # Track active voice sessions
        self.active_sessions: Set[str] = set()
        
        # Instruction update callbacks (voice agents register here)
        self._instruction_callbacks: Dict[str, Callable[[str], None]] = {}
        
        # Flag to signal instruction updates
        self._instruction_updated = False
        self._last_update_time: Optional[datetime] = None
        
        # Notification queue for voice agents
        self._notification_queues: Dict[str, asyncio.Queue] = {}
    
    def register_voice_session(self, session_id: str):
        """Register an active voice session."""
        self.active_sessions.add(session_id)
        if session_id not in self._notification_queues:
            self._notification_queues[session_id] = asyncio.Queue()
    
    def unregister_voice_session(self, session_id: str):
        """Unregister a voice session when it disconnects."""
        self.active_sessions.discard(session_id)
        if session_id in self._instruction_callbacks:
            del self._instruction_callbacks[session_id]
        if session_id in self._notification_queues:
            del self._notification_queues[session_id]
    
    def get_all_active_sessions(self) -> Set[str]:
        """Get all active voice session IDs."""
        return self.active_sessions.copy()
    
    async def send_notification_to_voice(self, message: str):
        """Send a notification to all active voice agents."""
        for session_id in self.active_sessions:
            if session_id in self._notification_queues:
                try:
                    await self._notification_queues[session_id].put(message)
                except Exception as e:
                    print(f"Error sending notification to session {session_id}: {e}")
    
    async def get_notification(self, session_id: str, timeout: float = 0.1) -> Optional[str]:
        """Get a notification for a specific voice session (non-blocking)."""
        if session_id not in self._notification_queues:
            return None
        
        try:
            return await asyncio.wait_for(
                self._notification_queues[session_id].get(),
                timeout=timeout
            )
        except asyncio.TimeoutError:
            return None
    
    def update_voice_instructions(self, session_id: str, instructions: str):
        """Update voice agent instructions for a specific session (called by chat agent)."""
        self.voice_instructions[session_id] = instructions
        self._instruction_updated = True
        self._last_update_time = datetime.now()
        
        # If there's a callback registered for this session, call it
        if session_id in self._instruction_callbacks:
            try:
                self._instruction_callbacks[session_id](instructions)
            except Exception:
                pass  # Don't let callback errors break the update
    
    def get_voice_instructions(self, session_id: str) -> Optional[str]:
        """Get current instructions for voice agent session."""
        # First check session-specific instructions
        if session_id in self.voice_instructions:
            return self.voice_instructions[session_id]
        # Then check default override
        if "default" in self.voice_instructions:
            return self.voice_instructions["default"]
        # Finally return original default
        return self.default_instruction
    
    def clear_voice_instructions(self, session_id: str):
        """Clear custom instructions for a session (revert to default)."""
        if session_id in self.voice_instructions:
            del self.voice_instructions[session_id]
    
    def set_default_instruction(self, instruction: str):
        """Set the default instruction for voice agent."""
        self.default_instruction = instruction
    
    def signal_instruction_update(self):
        """Signal that instructions have been updated."""
        self._instruction_updated = True
        self._last_update_time = datetime.now()
    
    def check_instruction_update(self) -> bool:
        """Check if instructions were updated (and reset flag)."""
        if self._instruction_updated:
            self._instruction_updated = False
            return True
        return False
    
    def get_last_update_time(self) -> Optional[datetime]:
        """Get the timestamp of the last instruction update."""
        return self._last_update_time
    
    def register_instruction_callback(self, session_id: str, callback: Callable[[str], None]):
        """Register a callback to be called when instructions are updated for a session."""
        self._instruction_callbacks[session_id] = callback


# Global bridge instance
agent_bridge = AgentBridge()
