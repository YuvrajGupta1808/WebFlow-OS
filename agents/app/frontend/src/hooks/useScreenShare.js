import { useRef, useCallback, useState } from 'react';

const SCREENSHOT_INTERVAL_MS = 5000;
const MAX_SCREENSHOT_WIDTH = 1920;
const JPEG_QUALITY = 0.9;

export function useScreenShare(videoRef, sendScreenshot) {
  const [isSharing, setIsSharing] = useState(false);
  const streamRef = useRef(null);
  const intervalRef = useRef(null);
  const frameCountRef = useRef(0);

  const captureAndSend = useCallback(() => {
    const video = videoRef?.current;
    if (!video || !streamRef.current || !video.videoWidth) return;
    const w = video.videoWidth;
    const h = video.videoHeight;
    if (w === 0 || h === 0) return;
    const scale = Math.min(1, MAX_SCREENSHOT_WIDTH / w);
    const cw = Math.round(w * scale);
    const ch = Math.round(h * scale);
    const canvas = document.createElement('canvas');
    canvas.width = cw;
    canvas.height = ch;
    const ctx = canvas.getContext('2d');
    ctx.drawImage(video, 0, 0, cw, ch);
    frameCountRef.current += 1;
    const caption = `Frame ${frameCountRef.current} at ${new Date().toISOString()}. Current browser view for commentary.`;
    canvas.toBlob(
      (blob) => {
        const reader = new FileReader();
        reader.onloadend = () => {
          const base64 = reader.result.split(',')[1];
          sendScreenshot?.(base64, caption);
        };
        reader.readAsDataURL(blob);
      },
      'image/jpeg',
      JPEG_QUALITY
    );
  }, [videoRef, sendScreenshot]);

  const stop = useCallback(() => {
    if (intervalRef.current) {
      clearInterval(intervalRef.current);
      intervalRef.current = null;
    }
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    }
    const video = videoRef?.current;
    if (video) video.srcObject = null;
    setIsSharing(false);
  }, [videoRef]);

  const start = useCallback(async () => {
    try {
      const stream = await navigator.mediaDevices.getDisplayMedia({
        video: { displaySurface: 'browser', width: { ideal: 1920 }, height: { ideal: 1080 } },
        audio: false,
      });
      streamRef.current = stream;
      const video = videoRef?.current;
      if (video) {
        video.srcObject = stream;
        await video.play();
        stream.getVideoTracks()[0].addEventListener('ended', stop);
      }
      intervalRef.current = setInterval(captureAndSend, SCREENSHOT_INTERVAL_MS);
      setTimeout(captureAndSend, 800);
      setIsSharing(true);
    } catch (err) {
      console.error('Screen share failed', err);
    }
  }, [videoRef, captureAndSend, stop]);

  return { start, stop, isSharing };
}
