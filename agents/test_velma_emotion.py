#!/usr/bin/env python3
"""
Continuous Velma emotion detection with laptop microphone.
Records 30 seconds, processes, sends to chatkit, then loops forever.
Press Ctrl+C to stop.
"""

import asyncio
import json
import os
import io
import wave
from pathlib import Path

import aiohttp
import sounddevice as sd
import numpy as np
from openai import AsyncOpenAI

# Load environment variables
from dotenv import load_dotenv
load_dotenv(Path(__file__).parent / "app" / ".env")

# Configuration
VELMA_API_KEY = os.getenv("VELMA_API_KEY", "b80ca4ab-613f-4155-a029-8e34efdea5d5")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
CHATKIT_ENDPOINT = "http://localhost:8000/chatkit/query"

# Audio settings
SAMPLE_RATE = 16000
CHANNELS = 1
RECORD_DURATION = 30  # seconds


class VelmaContinuousEmotionDetector:
    def __init__(self):
        self.openai_client = AsyncOpenAI(api_key=OPENAI_API_KEY)
        self.loop_count = 0
        
    def create_wav_bytes(self, audio_data):
        """Create a WAV file in memory from audio data."""
        buffer = io.BytesIO()
        with wave.open(buffer, 'wb') as wav_file:
            wav_file.setnchannels(CHANNELS)
            wav_file.setsampwidth(2)  # 16-bit
            wav_file.setframerate(SAMPLE_RATE)
            wav_file.writeframes(audio_data)
        buffer.seek(0)
        return buffer.read()
            
    def record_audio(self):
        """Record audio from microphone for specified duration."""
        print(f"\n{'='*60}")
        print(f"🎤 RECORDING FOR {RECORD_DURATION} SECONDS - SPEAK NOW!")
        print(f"{'='*60}\n")
        
        # Record audio synchronously
        audio_data = sd.rec(
            int(SAMPLE_RATE * RECORD_DURATION),
            samplerate=SAMPLE_RATE,
            channels=CHANNELS,
            dtype=np.float32
        )
        
        # Show countdown
        for i in range(RECORD_DURATION, 0, -1):
            print(f"\r⏱️  {i} seconds remaining...", end="", flush=True)
            sd.sleep(1000)
        
        sd.wait()
        
        print(f"\n✓ Recording complete!")
        
        # Convert to int16 bytes
        audio_int16 = (audio_data * 32767).astype(np.int16)
        return audio_int16.tobytes()
        
    async def process_with_velma(self, audio_bytes):
        """Send audio to Velma and get transcriptions with emotions."""
        url = (
            f"wss://modulate-developer-apis.com/api/velma-2-stt-streaming"
            f"?api_key={VELMA_API_KEY}"
            f"&speaker_diarization=true"
            f"&emotion_signal=true"
        )
        
        emotions_detected = []
        transcriptions = []
        
        print(f"\n[Velma] Connecting and sending audio...")
        
        try:
            async with aiohttp.ClientSession() as session:
                async with session.ws_connect(url) as ws:
                    # Create WAV
                    wav_data = self.create_wav_bytes(audio_bytes)
                    
                    # Send in chunks
                    CHUNK_SIZE = 8192
                    for i in range(0, len(wav_data), CHUNK_SIZE):
                        chunk = wav_data[i:i+CHUNK_SIZE]
                        await ws.send_bytes(chunk)
                        await asyncio.sleep(0.005)
                    
                    # Signal end
                    await ws.send_str("")
                    print(f"[Velma] ✓ Audio sent ({len(wav_data)//1024}KB)")
                    
                    # Listen for results
                    async for msg in ws:
                        if msg.type == aiohttp.WSMsgType.TEXT:
                            data = json.loads(msg.data)
                            
                            if data["type"] == "utterance":
                                u = data["utterance"]
                                text = u.get("text", "")
                                emotion = u.get("emotion", "Neutral")
                                
                                print(f"\n  🎤 '{text}'")
                                print(f"  🎭 Emotion: {emotion}")
                                
                                transcriptions.append(text)
                                emotions_detected.append({
                                    "emotion": emotion,
                                    "text": text
                                })
                                
                            elif data["type"] == "done":
                                print(f"\n[Velma] ✓ Done! ({data.get('duration_ms', 0)/1000:.1f}s processed)")
                                break
                                
                            elif data["type"] == "error":
                                print(f"\n[Velma] ✗ Error: {data.get('error')}")
                                break
                                
                        elif msg.type in (aiohttp.WSMsgType.ERROR, aiohttp.WSMsgType.CLOSE):
                            break
                            
        except Exception as e:
            print(f"[Velma] Error: {e}")
            
        return transcriptions, emotions_detected
        
    async def generate_instruction(self, emotions_detected):
        """Generate LLM instruction based on emotions."""
        if not emotions_detected:
            return None
            
        # Count emotions
        emotion_counts = {}
        for e in emotions_detected:
            emotion = e["emotion"]
            emotion_counts[emotion] = emotion_counts.get(emotion, 0) + 1
            
        dominant_emotion = max(emotion_counts.items(), key=lambda x: x[1])[0]
        
        print(f"\n[LLM] Dominant emotion: {dominant_emotion}")
        print(f"[LLM] All emotions: {emotion_counts}")
        
        recent_texts = [e["text"] for e in emotions_detected[-5:]]
        context = "\n".join([f"- {text}" for text in recent_texts])
        
        prompt = f"""Based on detected emotion "{dominant_emotion}" from these utterances:
{context}

Generate a 1-2 sentence instruction for a voice agent to adapt its behavior appropriately."""

        response = await self.openai_client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.7,
            max_tokens=100
        )
        
        instruction = response.choices[0].message.content.strip()
        print(f"[LLM] ✓ Instruction: {instruction}")
        
        return instruction
        
    async def send_to_chatkit(self, instruction):
        """Send instruction to voice agent via HTTP endpoint."""
        if not instruction:
            return
            
        print(f"\n[Voice Update] Sending instruction to voice agent...")
        
        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    "http://localhost:8000/voice/instructions",
                    json={"instructions": instruction},
                    timeout=aiohttp.ClientTimeout(total=10.0)
                ) as response:
                    if response.status == 200:
                        result = await response.json()
                        print(f"[Voice Update] ✓ Success! Updated {result.get('sessions_updated', 0)} session(s)")
                        print(f"[Voice Update] Instruction: {instruction[:80]}...")
                    else:
                        text = await response.text()
                        print(f"[Voice Update] ✗ Status {response.status}: {text}")
        except Exception as e:
            print(f"[Voice Update] ✗ Error: {e}")
            
    async def run_loop(self):
        """Run continuous emotion detection loop."""
        print(f"\n{'#'*60}")
        print(f"#  CONTINUOUS VELMA EMOTION DETECTION")
        print(f"#  Press Ctrl+C to stop")
        print(f"{'#'*60}")
        print(f"\nAPI Key: {VELMA_API_KEY[:10]}...{VELMA_API_KEY[-4:]}")
        print(f"Record Duration: {RECORD_DURATION}s")
        print(f"Chatkit: {CHATKIT_ENDPOINT}")
        
        while True:
            self.loop_count += 1
            
            print(f"\n\n{'='*60}")
            print(f"📍 LOOP #{self.loop_count}")
            print(f"{'='*60}")
            
            # Step 1: Record
            audio_bytes = self.record_audio()
            
            # Step 2: Process with Velma
            transcriptions, emotions = await self.process_with_velma(audio_bytes)
            
            # Step 3: Generate instruction
            instruction = await self.generate_instruction(emotions)
            
            # Step 4: Send to chatkit
            await self.send_to_chatkit(instruction)
            
            # Summary
            print(f"\n{'='*60}")
            print(f"📊 LOOP #{self.loop_count} SUMMARY")
            print(f"{'='*60}")
            print(f"Transcriptions: {len(transcriptions)}")
            print(f"Emotions: {len(emotions)}")
            if transcriptions:
                print(f"Text: {' '.join(transcriptions)[:100]}...")
            
            print(f"\n⏳ Starting next loop in 2 seconds...")
            await asyncio.sleep(2)


if __name__ == "__main__":
    detector = VelmaContinuousEmotionDetector()
    try:
        asyncio.run(detector.run_loop())
    except KeyboardInterrupt:
        print(f"\n\n{'='*60}")
        print(f"🛑 STOPPED BY USER")
        print(f"{'='*60}\n")
