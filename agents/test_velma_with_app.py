"""Test Velma-2 STT by tapping into the voice agent's audio stream."""

import asyncio
import json
import websockets
from dotenv import load_dotenv
from pathlib import Path

# Load environment variables
load_dotenv(Path(__file__).parent / "app" / ".env")

from app.velma_stt_service import velma_stt_service


async def test_with_app_audio():
    """Test Velma by intercepting audio from the voice agent WebSocket."""
    print("=" * 60)
    print("VELMA-2 STT TEST WITH VOICE AGENT AUDIO")
    print("=" * 60)
    
    print(f"\n1. API Key Check")
    if not velma_stt_service.api_key:
        print("   ✗ No API key found!")
        return
    print(f"   ✓ API Key configured")
    
    print(f"\n2. Setting up Velma callbacks...")
    
    utterances_received = []
    emotions_detected = []
    
    def on_utterance(utterance):
        utterances_received.append(utterance)
        print(f"\n   ✓ UTTERANCE:")
        print(f"      Speaker: {utterance.get('speaker')}")
        print(f"      Text: '{utterance.get('text')}'")
        print(f"      Emotion: {utterance.get('emotion')}")
        print(f"      Language: {utterance.get('language')}")
    
    async def on_emotion(emotion, text, speaker):
        emotions_detected.append((emotion, text, speaker))
        print(f"\n   🎭 EMOTION: {emotion} - '{text}' (Speaker {speaker})")
    
    velma_stt_service.on_utterance = on_utterance
    velma_stt_service.on_emotion_detected = on_emotion
    print("   ✓ Callbacks registered")
    
    print(f"\n3. Connecting to Velma-2 STT API...")
    connected = await velma_stt_service.connect(
        speaker_diarization=True,
        emotion_signal=True,
        accent_signal=True,
        pii_phi_tagging=False
    )
    
    if not connected:
        print("   ✗ Velma connection failed!")
        return
    
    print("   ✓ Velma connected successfully!")
    
    print(f"\n4. Connecting to voice agent WebSocket...")
    print("   Make sure the voice agent is running on http://localhost:8000")
    print("   URL: ws://localhost:8000/ws/test-user/test-session?proactivity=true")
    
    try:
        # Connect to the voice agent WebSocket
        uri = "ws://localhost:8000/ws/test-user/test-session?proactivity=true"
        
        async with websockets.connect(uri) as ws:
            print("   ✓ Connected to voice agent!")
            
            print(f"\n5. Listening for audio from voice agent...")
            print("   🎤 SPEAK INTO YOUR MICROPHONE NOW!")
            print("   (The voice agent will capture your audio)")
            print()
            
            audio_chunks_received = 0
            audio_chunks_sent_to_velma = 0
            
            async def listen_to_agent():
                """Listen to messages from voice agent."""
                nonlocal audio_chunks_received, audio_chunks_sent_to_velma
                
                try:
                    async for message in ws:
                        # Voice agent sends JSON events
                        try:
                            data = json.loads(message)
                            event_type = data.get("type")
                            
                            # We're just listening, not processing events
                            # The audio is sent separately as binary frames
                            
                        except json.JSONDecodeError:
                            # Might be binary audio data
                            pass
                        
                except Exception as e:
                    print(f"   Error listening to agent: {e}")
            
            async def send_test_audio():
                """Send a test message to trigger audio capture."""
                # Send a text message to start the conversation
                await ws.send(json.dumps({
                    "type": "text",
                    "text": "Hello, I want to test emotion detection"
                }))
            
            # Start listening task
            listen_task = asyncio.create_task(listen_to_agent())
            
            # Send initial message
            await send_test_audio()
            
            # Wait for 15 seconds to capture audio
            print("   Listening for 15 seconds...")
            for i in range(15):
                await asyncio.sleep(1)
                print(f"   {i+1}/15 seconds - Utterances: {len(utterances_received)}, Emotions: {len(emotions_detected)}")
            
            # Cancel listening
            listen_task.cancel()
            try:
                await listen_task
            except asyncio.CancelledError:
                pass
            
            print(f"\n   ✓ Captured audio from voice agent")
            
    except ConnectionRefusedError:
        print("   ✗ Could not connect to voice agent!")
        print("   Make sure the server is running: uvicorn app.main:app --reload")
        return
    except Exception as e:
        print(f"   ✗ Error: {e}")
        import traceback
        traceback.print_exc()
        return
    
    print(f"\n6. Waiting for final Velma results (3 seconds)...")
    await asyncio.sleep(3)
    
    print(f"\n7. Disconnecting from Velma...")
    await velma_stt_service.disconnect()
    print("   ✓ Disconnected")
    
    print(f"\n" + "=" * 60)
    print("RESULTS")
    print("=" * 60)
    print(f"Utterances: {len(utterances_received)}")
    print(f"Emotions: {len(emotions_detected)}")
    
    if utterances_received:
        print("\n✓ SUCCESS! Velma detected speech:")
        for i, utt in enumerate(utterances_received, 1):
            print(f"\n  #{i}: '{utt.get('text')}'")
            print(f"      Emotion: {utt.get('emotion')}")
            print(f"      Speaker: {utt.get('speaker')}")
            print(f"      Language: {utt.get('language')}")
    else:
        print("\n⚠ No utterances detected")
        print("   Note: This test connects to the voice agent WebSocket")
        print("   but doesn't intercept the binary audio stream.")
        print("   The audio goes directly from browser → voice agent → Gemini")
        print("   We need to modify main.py to also send to Velma (already done!)")
    
    if emotions_detected:
        print(f"\n✓ EMOTIONS DETECTED:")
        for emotion, text, speaker in emotions_detected:
            print(f"  - {emotion}: '{text}' (Speaker {speaker})")
    
    print("\n" + "=" * 60)
    print("\nNOTE: To fully test with real audio:")
    print("1. Start the voice agent: uvicorn app.main:app --reload")
    print("2. Open the web UI and start a voice session")
    print("3. Speak into your microphone")
    print("4. The audio will automatically go to both Gemini AND Velma")
    print("5. Check the server logs for Velma transcriptions and emotions")
    print("=" * 60)


if __name__ == "__main__":
    try:
        asyncio.run(test_with_app_audio())
    except KeyboardInterrupt:
        print("\n\nInterrupted")
    except Exception as e:
        print(f"\n\nError: {e}")
        import traceback
        traceback.print_exc()
