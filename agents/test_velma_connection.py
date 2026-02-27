"""Test script to verify Velma-2 STT API connection with microphone audio."""

import asyncio
import sounddevice as sd
import numpy as np
from dotenv import load_dotenv
from pathlib import Path

# Load environment variables
load_dotenv(Path(__file__).parent / "app" / ".env")

from app.velma_stt_service import velma_stt_service


async def test_with_microphone():
    """Test Velma-2 STT connection with real microphone audio."""
    print("=" * 60)
    print("VELMA-2 STT MICROPHONE TEST")
    print("=" * 60)
    
    print(f"\n1. API Key Check")
    if not velma_stt_service.api_key:
        print("   ✗ No API key found!")
        return
    print(f"   ✓ API Key: {velma_stt_service.api_key[:10]}...{velma_stt_service.api_key[-4:]}")
    
    print(f"\n2. Setting up callbacks...")
    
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
        print("   ✗ Connection failed!")
        return
    
    print("   ✓ Connected successfully!")
    
    print(f"\n4. Setting up microphone...")
    SAMPLE_RATE = 16000
    CHANNELS = 1
    DTYPE = np.int16
    BLOCKSIZE = 256
    
    recording = True
    chunks_sent = [0]
    audio_queue = asyncio.Queue()
    
    def audio_callback(indata, frames, time_info, status):
        """Sync callback - puts audio in queue."""
        if recording:
            audio_bytes = indata.copy().tobytes()
            try:
                audio_queue.put_nowait(audio_bytes)
                chunks_sent[0] += 1
            except:
                pass
    
    async def process_audio():
        """Async task - sends audio to Velma."""
        while recording:
            try:
                audio_bytes = await asyncio.wait_for(audio_queue.get(), timeout=0.1)
                await velma_stt_service.send_audio(audio_bytes)
            except asyncio.TimeoutError:
                continue
    
    print(f"\n5. Recording from microphone for 10 seconds...")
    print("   🎤 SPEAK NOW! Say something with emotion!")
    print("   (Examples: 'I am so excited!', 'This is frustrating')")
    print()
    
    try:
        process_task = asyncio.create_task(process_audio())
        
        stream = sd.InputStream(
            samplerate=SAMPLE_RATE,
            channels=CHANNELS,
            dtype=DTYPE,
            blocksize=BLOCKSIZE,
            callback=audio_callback
        )
        
        with stream:
            print("   ✓ Microphone active")
            for i in range(10):
                await asyncio.sleep(1)
                print(f"   Recording... {i+1}/10s (sent {chunks_sent[0]} chunks)")
            recording = False
            await process_task
        
        print(f"   ✓ Recording complete! Sent {chunks_sent[0]} chunks")
        
    except Exception as e:
        print(f"   ✗ Error: {e}")
        recording = False
    
    print(f"\n6. Waiting for final results (3 seconds)...")
    await asyncio.sleep(3)
    
    print(f"\n7. Disconnecting...")
    await velma_stt_service.disconnect()
    print("   ✓ Disconnected")
    
    print(f"\n" + "=" * 60)
    print("RESULTS")
    print("=" * 60)
    print(f"Utterances: {len(utterances_received)}")
    print(f"Emotions: {len(emotions_detected)}")
    
    if utterances_received:
        print("\n✓ SUCCESS!")
        for i, utt in enumerate(utterances_received, 1):
            print(f"\n  #{i}: '{utt.get('text')}'")
            print(f"      Emotion: {utt.get('emotion')}, Speaker: {utt.get('speaker')}")
    else:
        print("\n⚠ No utterances (speak louder or check mic)")
    
    if emotions_detected:
        print(f"\n✓ EMOTIONS:")
        for emotion, text, speaker in emotions_detected:
            print(f"  - {emotion}: '{text}'")
    
    print("\n" + "=" * 60)


if __name__ == "__main__":
    try:
        asyncio.run(test_with_microphone())
    except KeyboardInterrupt:
        print("\n\nInterrupted")
    except Exception as e:
        print(f"\n\nError: {e}")
        import traceback
        traceback.print_exc()
