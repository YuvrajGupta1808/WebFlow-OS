import { useRef, useCallback, useState } from 'react';

const WORKLET_PLAYER_URL = '/js/pcm-player-processor.js';
const WORKLET_RECORDER_URL = '/js/pcm-recorder-processor.js';

function convertFloat32ToPCM(inputData) {
  const pcm16 = new Int16Array(inputData.length);
  for (let i = 0; i < inputData.length; i++) {
    pcm16[i] = inputData[i] * 0x7fff;
  }
  return pcm16.buffer;
}

export function useAudio(sendBinary) {
  const [isActive, setIsActive] = useState(false);
  const playerNodeRef = useRef(null);
  const playerContextRef = useRef(null);
  const recorderNodeRef = useRef(null);
  const recorderContextRef = useRef(null);
  const micStreamRef = useRef(null);

  const startAudio = useCallback(async () => {
    const base = window.location.origin;
    try {
      const playerCtx = new AudioContext({ sampleRate: 24000 });
      await playerCtx.audioWorklet.addModule(base + WORKLET_PLAYER_URL);
      const playerNode = new AudioWorkletNode(playerCtx, 'pcm-player-processor');
      playerNode.connect(playerCtx.destination);
      playerNodeRef.current = playerNode;
      playerContextRef.current = playerCtx;

      const recorderCtx = new AudioContext({ sampleRate: 16000 });
      await recorderCtx.audioWorklet.addModule(base + WORKLET_RECORDER_URL);
      const micStream = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1 } });
      micStreamRef.current = micStream;
      const source = recorderCtx.createMediaStreamSource(micStream);
      const recorderNode = new AudioWorkletNode(recorderCtx, 'pcm-recorder-processor');
      source.connect(recorderNode);
      recorderNode.port.onmessage = (event) => {
        const pcmData = convertFloat32ToPCM(event.data);
        sendBinary?.(pcmData);
      };
      recorderNodeRef.current = recorderNode;
      recorderContextRef.current = recorderCtx;
      setIsActive(true);
    } catch (err) {
      console.error('startAudio failed', err);
    }
  }, [sendBinary]);

  const stopAudio = useCallback(() => {
    if (micStreamRef.current) {
      micStreamRef.current.getTracks().forEach((t) => t.stop());
      micStreamRef.current = null;
    }
    try {
      if (playerNodeRef.current) playerNodeRef.current.disconnect();
    } catch (_) {}
    playerNodeRef.current = null;
    if (playerContextRef.current) {
      playerContextRef.current.close();
      playerContextRef.current = null;
    }
    try {
      if (recorderNodeRef.current) recorderNodeRef.current.disconnect();
    } catch (_) {}
    recorderNodeRef.current = null;
    if (recorderContextRef.current) {
      recorderContextRef.current.close();
      recorderContextRef.current = null;
    }
    setIsActive(false);
  }, []);

  const playAgentAudio = useCallback((base64Data) => {
    if (!playerNodeRef.current) return;
    let standard = base64Data.replace(/-/g, '+').replace(/_/g, '/');
    while (standard.length % 4) standard += '=';
    const binary = Uint8Array.from(atob(standard), (c) => c.charCodeAt(0));
    playerNodeRef.current.port.postMessage(binary.buffer);
  }, []);

  const endAgentAudio = useCallback(() => {
    if (playerNodeRef.current) {
      playerNodeRef.current.port.postMessage({ command: 'endOfAudio' });
    }
  }, []);

  return {
    startAudio,
    stopAudio,
    isActive,
    playAgentAudio,
    endAgentAudio,
  };
}
