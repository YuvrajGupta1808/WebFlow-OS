"""
Velma-2 STT Streaming Service for real-time emotion detection.

This service connects to the Velma-2 STT Streaming API to:
1. Transcribe audio from browser and user
2. Detect emotions in real-time
3. Use OpenAI mini model to generate adaptive voice instructions
4. Update voice agent behavior via chatkit endpoint
"""

import asyncio
import json
import logging
import os
from typing import Optional, Callable, Dict, Any
from collections import deque
from datetime import datetime

import aiohttp
from openai import AsyncOpenAI

logger = logging.getLogger(__name__)


class VelmaSTTService:
    """Service for streaming audio to Velma-2 STT API with emotion detection."""
    
    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or os.getenv("VELMA_API_KEY")
        if not self.api_key:
            logger.warning("VELMA_API_KEY not set - emotion detection disabled")
        
        # Initialize OpenAI client for instruction generation
        self.openai_client = AsyncOpenAI(api_key=os.getenv("OPENAI_API_KEY"))
        
        self.ws: Optional[aiohttp.ClientWebSocketResponse] = None
        self.session: Optional[aiohttp.ClientSession] = None
        self.is_connected = False
        self._connection_lock = asyncio.Lock()
        self._listen_task: Optional[asyncio.Task] = None
        
        # Callbacks
        self.on_utterance: Optional[Callable[[Dict[str, Any]], None]] = None
        self.on_emotion_detected: Optional[Callable[[str, str, int], None]] = None
        
        # Recent emotions for analysis
        self.recent_emotions = deque(maxlen=10)
        
        # Track last instruction update to avoid spam
        self.last_instruction_update: Optional[datetime] = None
        self.instruction_cooldown_seconds = 30  # Wait 30s between updates
        
        # Track active sessions
        self.active_sessions: set = set()
    
    async def connect(
        self,
        speaker_diarization: bool = True,
        emotion_signal: bool = True,
        accent_signal: bool = True,
        pii_phi_tagging: bool = False,
        max_retries: int = 3
    ):
        """Connect to Velma-2 STT Streaming API (singleton connection)."""
        async with self._connection_lock:
            # If already connected, just return success
            if self.is_connected and self.ws and not self.ws.closed:
                logger.info("[Velma] Already connected to Velma-2 STT")
                return True
            
            if not self.api_key:
                logger.error("[Velma] Cannot connect: VELMA_API_KEY not set")
                return False
            
            url = (
                f"wss://modulate-developer-apis.com/api/velma-2-stt-streaming"
                f"?api_key={self.api_key}"
                f"&speaker_diarization={'true' if speaker_diarization else 'false'}"
                f"&emotion_signal={'true' if emotion_signal else 'false'}"
                f"&accent_signal={'true' if accent_signal else 'false'}"
                f"&pii_phi_tagging={'true' if pii_phi_tagging else 'false'}"
            )
            
            logger.info(f"[Velma] Connecting to Velma-2 STT API...")
            logger.info(f"[Velma] URL: wss://modulate-developer-apis.com/api/velma-2-stt-streaming?api_key=***&emotion_signal={emotion_signal}&speaker_diarization={speaker_diarization}")
            
            for attempt in range(max_retries):
                try:
                    # Create new session for each attempt
                    if self.session and not self.session.closed:
                        await self.session.close()
                    
                    self.session = aiohttp.ClientSession()
                    logger.info(f"[Velma] Connection attempt {attempt + 1}/{max_retries}...")
                    
                    self.ws = await self.session.ws_connect(url)
                    logger.info("[Velma] WebSocket connection established")
                    
                    self.is_connected = True
                    
                    logger.info("[Velma] ✓ Connected to Velma-2 STT Streaming API")
                    logger.info(f"[Velma] WebSocket state: closed={self.ws.closed}")
                    
                    # Start listening for messages
                    self._listen_task = asyncio.create_task(self._listen_for_messages())
                    logger.info("[Velma] ✓ Message listener task created")
                    
                    # Give it a moment to start
                    await asyncio.sleep(0.1)
                    
                    if self._listen_task.done():
                        logger.error("[Velma] ✗ Listener task died immediately!")
                        try:
                            await self._listen_task
                        except Exception as e:
                            logger.error(f"[Velma] Listener error: {e}")
                            import traceback
                            traceback.print_exc()
                        return False
                    
                    logger.info("[Velma] ✓ Listener task is running and ready")
                    return True
                    
                except aiohttp.client_exceptions.WSServerHandshakeError as e:
                    logger.warning(f"[Velma] Connection attempt {attempt + 1} failed: {e.status} - {e.message}")
                    if attempt < max_retries - 1:
                        wait_time = (attempt + 1) * 2  # 2s, 4s, 6s
                        logger.info(f"[Velma] Retrying in {wait_time}s...")
                        await asyncio.sleep(wait_time)
                    else:
                        logger.error(f"[Velma] ❌ All {max_retries} connection attempts failed")
                        self.is_connected = False
                        return False
                        
                except Exception as e:
                    logger.error(f"[Velma] ❌ Failed to connect to Velma-2 STT: {e}")
                    import traceback
                    traceback.print_exc()
                    if attempt < max_retries - 1:
                        await asyncio.sleep(2)
                    else:
                        self.is_connected = False
                        return False
            
            return False
    
    def register_session(self, session_id: str):
        """Register an active voice session."""
        self.active_sessions.add(session_id)
        logger.info(f"Registered session {session_id} with Velma STT (total: {len(self.active_sessions)})")
    
    def unregister_session(self, session_id: str):
        """Unregister a voice session."""
        self.active_sessions.discard(session_id)
        logger.info(f"Unregistered session {session_id} from Velma STT (remaining: {len(self.active_sessions)})")
        
        # If no more active sessions, disconnect
        if len(self.active_sessions) == 0:
            logger.info("No active sessions, will disconnect from Velma STT")
            asyncio.create_task(self.disconnect())
    
    async def disconnect(self):
        """Disconnect from Velma-2 STT API."""
        async with self._connection_lock:
            if self._listen_task and not self._listen_task.done():
                self._listen_task.cancel()
                try:
                    await self._listen_task
                except asyncio.CancelledError:
                    pass
            
            if self.ws and not self.ws.closed:
                try:
                    # Send empty text frame to signal end of audio
                    await self.ws.send_str("")
                    await self.ws.close()
                except Exception as e:
                    logger.error(f"Error closing WebSocket: {e}")
            
            if self.session and not self.session.closed:
                await self.session.close()
            
            self.is_connected = False
            logger.info("Disconnected from Velma-2 STT")
    
    async def send_audio(self, audio_data: bytes):
        """Send audio data to Velma-2 STT API."""
        if not self.is_connected or not self.ws:
            logger.warning(f"[Velma] Cannot send audio: not connected (is_connected={self.is_connected}, ws={self.ws is not None})")
            return
        
        if self.ws.closed:
            logger.warning(f"[Velma] WebSocket is closed")
            self.is_connected = False
            return
        
        try:
            # Send audio chunk
            await self.ws.send_bytes(audio_data)
            
            # Track chunks for periodic completion signal
            if not hasattr(self, '_audio_chunk_count'):
                self._audio_chunk_count = 0
                logger.info(f"[Velma] Initialized audio chunk counter")
            
            self._audio_chunk_count += 1
            
            # Log every 50 chunks to show progress
            if self._audio_chunk_count % 50 == 0:
                logger.info(f"[Velma] Sent {self._audio_chunk_count} audio chunks so far...")
            
            # Every 125 chunks (2 seconds at 256 bytes/chunk, 16kHz), signal completion
            # This allows Velma to transcribe in near real-time
            if self._audio_chunk_count >= 125:
                # Send empty string to signal end of this segment
                await self.ws.send_str("")
                logger.info(f"[Velma] ✓ Signaled segment completion after {self._audio_chunk_count} chunks (expecting transcription soon...)")
                self._audio_chunk_count = 0
            
        except Exception as e:
            logger.error(f"[Velma] Error sending audio: {e}")
            import traceback
            traceback.print_exc()
            self.is_connected = False
    
    async def _listen_for_messages(self):
        """Listen for messages from Velma-2 STT API."""
        if not self.ws:
            logger.error("[Velma] Cannot listen: no WebSocket")
            return
        
        logger.info("[Velma] ✓ Started listening for messages from Velma API...")
        logger.info(f"[Velma] WebSocket state: closed={self.ws.closed}")
        
        message_count = 0
        try:
            async for msg in self.ws:
                message_count += 1
                logger.info(f"[Velma] <<< Received message #{message_count}, type={msg.type}")
                
                if msg.type == aiohttp.WSMsgType.TEXT:
                    try:
                        data = json.loads(msg.data)
                        msg_type = data.get('type', 'unknown')
                        logger.info(f"[Velma] Message type: {msg_type}, data: {json.dumps(data)[:200]}")
                        await self._handle_message(data)
                    except json.JSONDecodeError as e:
                        logger.error(f"[Velma] Failed to parse message: {e}, raw: {msg.data[:200]}")
                
                elif msg.type in (aiohttp.WSMsgType.ERROR, aiohttp.WSMsgType.CLOSE, aiohttp.WSMsgType.CLOSED):
                    logger.warning(f"[Velma] WebSocket closed/error: type={msg.type}, data={msg.data}")
                    self.is_connected = False
                    break
                else:
                    logger.warning(f"[Velma] Unexpected message type: {msg.type}")
        
        except Exception as e:
            logger.error(f"[Velma] Error in message listener: {e}", exc_info=True)
            self.is_connected = False
        
        logger.info(f"[Velma] Stopped listening (received {message_count} messages total)")
    
    async def _handle_message(self, data: Dict[str, Any]):
        """Handle messages from Velma-2 STT API."""
        msg_type = data.get("type")
        
        if msg_type == "utterance":
            utterance = data.get("utterance", {})
            
            # Log the utterance
            speaker = utterance.get("speaker", 0)
            text = utterance.get("text", "")
            emotion = utterance.get("emotion")
            accent = utterance.get("accent")
            
            logger.info(
                f"[Velma STT] ✓ Speaker {speaker}: '{text}' "
                f"(emotion: {emotion}, accent: {accent})"
            )
            
            # Call utterance callback
            if self.on_utterance:
                try:
                    self.on_utterance(utterance)
                except Exception as e:
                    logger.error(f"Error in utterance callback: {e}")
            
            # Handle emotion detection
            if emotion and emotion != "Neutral":
                self.recent_emotions.append({
                    "emotion": emotion,
                    "speaker": speaker,
                    "timestamp": datetime.now(),
                    "text": text
                })
                
                logger.info(f"[Velma STT] 🎭 Emotion detected: {emotion} (total recent: {len(self.recent_emotions)})")
                
                # Call emotion callback
                if self.on_emotion_detected:
                    try:
                        await self.on_emotion_detected(emotion, text, speaker)
                    except Exception as e:
                        logger.error(f"Error in emotion callback: {e}")
        
        elif msg_type == "done":
            duration_ms = data.get("duration_ms", 0)
            logger.info(f"[Velma STT] ✓ Transcription complete: {duration_ms}ms")
        
        elif msg_type == "error":
            error = data.get("error", "Unknown error")
            logger.error(f"[Velma STT] ❌ Error: {error}")
    
    def get_dominant_emotion(self, window_size: int = 5) -> Optional[str]:
        """Get the most common emotion in recent utterances."""
        if not self.recent_emotions:
            return None
        
        # Get last N emotions
        recent = list(self.recent_emotions)[-window_size:]
        
        # Count emotions
        emotion_counts: Dict[str, int] = {}
        for item in recent:
            emotion = item["emotion"]
            emotion_counts[emotion] = emotion_counts.get(emotion, 0) + 1
        
        # Return most common
        if emotion_counts:
            return max(emotion_counts.items(), key=lambda x: x[1])[0]
        
        return None
    
    async def generate_instruction_with_llm(self, emotion: str, recent_texts: list[str]) -> Optional[str]:
        """Use OpenAI mini model to generate adaptive voice instructions based on emotion."""
        try:
            # Build context from recent utterances
            context = "\n".join([f"- {text}" for text in recent_texts[-5:]])
            
            prompt = f"""You are an AI assistant that adapts voice agent instructions based on user emotions.

Current detected emotion: {emotion}

Recent user utterances:
{context}

Generate clear, concise instructions for a voice agent on how to adapt its behavior to better serve this user based on their emotional state. The instructions should:
1. Be specific and actionable
2. Address the detected emotion appropriately
3. Improve user experience and engagement
4. Be 2-3 sentences maximum

Instructions:"""

            response = await self.openai_client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[
                    {"role": "system", "content": "You are an expert at creating adaptive AI voice agent instructions based on user emotional states."},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.7,
                max_tokens=150
            )
            
            instruction = response.choices[0].message.content.strip()
            logger.info(f"[LLM] Generated instruction for {emotion}: {instruction}")
            return instruction
            
        except Exception as e:
            logger.error(f"Error generating instruction with LLM: {e}")
            return None
    
    async def send_instruction_update(self, instruction: str) -> bool:
        """Send instruction update to chatkit endpoint."""
        try:
            logger.info(f"[Instruction Update] Sending to chatkit endpoint: {instruction[:100]}...")
            
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    "http://localhost:8000/chatkit/query",
                    json={"message": instruction},
                    timeout=aiohttp.ClientTimeout(total=10.0)
                ) as response:
                    if response.status == 200:
                        result = await response.json()
                        logger.info(f"[Instruction Update] Successfully sent to chatkit. Response: {result.get('response', '')[:100]}...")
                        return True
                    else:
                        logger.warning(f"[Instruction Update] Failed with status {response.status}")
                        return False
        except Exception as e:
            logger.error(f"[Instruction Update] Error: {e}")
            return False
    
    def should_update_instructions(self, threshold: int = 3) -> bool:
        """Check if we should update instructions based on emotion patterns and cooldown."""
        # Check cooldown
        if self.last_instruction_update:
            elapsed = (datetime.now() - self.last_instruction_update).total_seconds()
            if elapsed < self.instruction_cooldown_seconds:
                logger.debug(f"[Instruction Update] Cooldown active ({elapsed:.1f}s / {self.instruction_cooldown_seconds}s)")
                return False
        
        if len(self.recent_emotions) < threshold:
            return False
        
        # Check if the same non-neutral emotion appears multiple times recently
        recent = list(self.recent_emotions)[-threshold:]
        emotions = [item["emotion"] for item in recent]
        
        # Count most common emotion
        emotion_counts: Dict[str, int] = {}
        for emotion in emotions:
            if emotion != "Neutral":
                emotion_counts[emotion] = emotion_counts.get(emotion, 0) + 1
        
        # If any emotion appears at least threshold times, update
        return any(count >= threshold for count in emotion_counts.values())
    
    async def process_emotion_and_update(self):
        """Process recent emotions, generate instructions with LLM, and update voice agent."""
        if not self.should_update_instructions(threshold=2):
            return
        
        dominant_emotion = self.get_dominant_emotion()
        if not dominant_emotion or dominant_emotion == "Neutral":
            return
        
        logger.info(f"[Emotion Processing] Dominant emotion: {dominant_emotion}")
        
        # Get recent texts for context
        recent_texts = [item["text"] for item in list(self.recent_emotions)[-5:]]
        
        # Generate instruction with LLM
        instruction = await self.generate_instruction_with_llm(dominant_emotion, recent_texts)
        
        if instruction:
            # Send to chatkit endpoint
            success = await self.send_instruction_update(instruction)
            
            if success:
                self.last_instruction_update = datetime.now()
                logger.info(f"[Emotion Processing] Voice instructions updated based on {dominant_emotion}")
            else:
                logger.warning(f"[Emotion Processing] Failed to update voice instructions")


# Global service instance
velma_stt_service = VelmaSTTService()
