import { useEffect, useRef, useCallback, useState } from 'react';

const USER_ID = 'demo-user';

function getSessionId() {
  return 'demo-session-' + Math.random().toString(36).substring(7);
}

export function getWebSocketUrl(sessionId, proactivity, affectiveDialog) {
  const wsProtocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
  const baseUrl = `${wsProtocol}//${window.location.host}/ws/${USER_ID}/${sessionId}`;
  const params = new URLSearchParams();
  if (proactivity) params.append('proactivity', 'true');
  if (affectiveDialog) params.append('affective_dialog', 'true');
  const qs = params.toString();
  return qs ? `${baseUrl}?${qs}` : baseUrl;
}

export function useWebSocket(proactivity, affectiveDialog, onMessage, onOpen) {
  const [readyState, setReadyState] = useState(WebSocket.CLOSED);
  const [sessionId] = useState(getSessionId);
  const wsRef = useRef(null);
  const onMessageRef = useRef(onMessage);
  const onOpenRef = useRef(onOpen);
  onMessageRef.current = onMessage;
  onOpenRef.current = onOpen;

  const connect = useCallback(() => {
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      wsRef.current.close();
    }
    const url = getWebSocketUrl(sessionId, proactivity, affectiveDialog);
    const ws = new WebSocket(url);
    wsRef.current = ws;

    ws.onopen = () => {
      setReadyState(WebSocket.OPEN);
      onOpenRef.current?.();
    };

    ws.onclose = () => {
      setReadyState(WebSocket.CLOSED);
    };

    ws.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data);
        onMessageRef.current?.(data);
      } catch (_) {
        // binary or non-JSON
        onMessageRef.current?.({ _binary: event.data });
      }
    };

    ws.onerror = () => {
      setReadyState(WebSocket.CLOSED);
    };

    return () => {
      ws.close();
      wsRef.current = null;
    };
  }, [sessionId, proactivity, affectiveDialog]);

  useEffect(() => {
    const cleanup = connect();
    return cleanup;
  }, [connect]);

  const sendText = useCallback((text) => {
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type: 'text', text }));
    }
  }, []);

  const sendJson = useCallback((obj) => {
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify(obj));
    }
  }, []);

  const sendBinary = useCallback((data) => {
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(data);
    }
  }, []);

  return {
    readyState,
    sessionId,
    userId: USER_ID,
    sendText,
    sendJson,
    sendBinary,
    reconnect: connect,
  };
}
