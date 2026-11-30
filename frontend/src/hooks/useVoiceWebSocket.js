/**
 * MIRA Frontend - Voice WebSocket Hook
 * Provides bidirectional real-time communication for live speech-to-text,
 * AI responses, synthesized audio playback, and instantaneous barge-in.
 */
import { useState, useRef, useEffect, useCallback } from 'react';

/**
 * Resolves the Voice WebSocket URL.
 * Priority:
 * 1. import.meta.env.VITE_WS_URL (e.g. 'wss://mira-ai-xe8n.onrender.com')
 * 2. Derived from import.meta.env.VITE_API_URL
 * 3. Local development fallback via Vite proxy (window.location.host /ws/voice)
 */
function getVoiceWebSocketUrl(token) {
  const envWsUrl = import.meta.env?.VITE_WS_URL?.trim();
  const envApiUrl = import.meta.env?.VITE_API_URL?.trim();

  let targetUrl = '';

  if (envWsUrl) {
    targetUrl = envWsUrl;
    if (targetUrl.startsWith('https://')) {
      targetUrl = targetUrl.replace(/^https:\/\//, 'wss://');
    } else if (targetUrl.startsWith('http://')) {
      targetUrl = targetUrl.replace(/^http:\/\//, 'ws://');
    }
    // In production HTTPS, enforce secure WebSockets (WSS)
    if (typeof window !== 'undefined' && window.location.protocol === 'https:' && targetUrl.startsWith('ws://')) {
      targetUrl = targetUrl.replace(/^ws:\/\//, 'wss://');
    }
  } else if (envApiUrl && (envApiUrl.startsWith('http://') || envApiUrl.startsWith('https://'))) {
    // Derive WebSocket endpoint from VITE_API_URL if VITE_WS_URL is unset
    const cleanApi = envApiUrl.replace(/\/api\/?$/, '').replace(/\/+$/, '');
    if (cleanApi.startsWith('https://')) {
      targetUrl = cleanApi.replace(/^https:\/\//, 'wss://');
    } else {
      const isHttps = typeof window !== 'undefined' && window.location.protocol === 'https:';
      targetUrl = isHttps
        ? cleanApi.replace(/^http:\/\//, 'wss://')
        : cleanApi.replace(/^http:\/\//, 'ws://');
    }
  }

  if (targetUrl) {
    let clean = targetUrl.replace(/\/+$/, '');
    if (!clean.endsWith('/ws/voice')) {
      if (clean.endsWith('/ws')) {
        clean = `${clean}/voice`;
      } else {
        clean = `${clean}/ws/voice`;
      }
    }
    return `${clean}?token=${encodeURIComponent(token)}`;
  }

  // Local development default using Vite's /ws proxy
  const protocol = typeof window !== 'undefined' && window.location.protocol === 'https:' ? 'wss:' : 'ws:';
  const host = typeof window !== 'undefined' ? window.location.host : 'localhost:5173';
  return `${protocol}//${host}/ws/voice?token=${encodeURIComponent(token)}`;
}

export function useVoiceWebSocket({
  token,
  onTranscript,
  onAIResponse,
  onAudio,
  onTurnComplete,
  onInterrupted,
  onError,
}) {
  const [isConnected, setIsConnected] = useState(false);
  const [sessionState, setSessionState] = useState('idle'); // idle, listening, processing, speaking
  const wsRef = useRef(null);
  const reconnectTimeoutRef = useRef(null);

  // Connect WebSocket when token is available
  useEffect(() => {
    if (!token) {
      if (wsRef.current) wsRef.current.close();
      setIsConnected(false);
      return;
    }

    let isUnmounted = false;

    function connect() {
      const wsUrl = getVoiceWebSocketUrl(token);

      const ws = new WebSocket(wsUrl);
      wsRef.current = ws;

      ws.onopen = () => {
        if (isUnmounted) return;
        setIsConnected(true);
        console.log('[MIRA WS] Connected to Voice WebSocket');
      };

      ws.onmessage = (event) => {
        if (isUnmounted) return;
        try {
          const data = JSON.parse(event.data);
          const type = data.type;

          if (type === 'status') {
            setSessionState(data.state || 'idle');
          } else if (type === 'transcript') {
            if (onTranscript) onTranscript(data);
          } else if (type === 'ai_response') {
            if (onAIResponse) onAIResponse(data);
          } else if (type === 'audio') {
            if (onAudio) onAudio(data);
          } else if (type === 'turn_complete') {
            if (onTurnComplete) onTurnComplete(data);
          } else if (type === 'interrupted') {
            setSessionState('idle');
            if (onInterrupted) onInterrupted();
          } else if (type === 'error') {
            console.error('[MIRA WS Error]:', data.message);
            if (onError) onError(data.message);
          }
        } catch (err) {
          console.warn('[MIRA WS] Received non-JSON message:', err);
        }
      };

      ws.onclose = (event) => {
        if (isUnmounted) return;
        setIsConnected(false);
        setSessionState('idle');
        console.log('[MIRA WS] Closed:', event.code, event.reason);

        // Only reconnect if not a deliberate policy violation
        if (event.code !== 1008 && event.code !== 1000) {
          reconnectTimeoutRef.current = setTimeout(connect, 2000);
        }
      };

      ws.onerror = (err) => {
        console.warn('[MIRA WS] Error event:', err);
      };
    }

    connect();

    return () => {
      isUnmounted = true;
      if (reconnectTimeoutRef.current) clearTimeout(reconnectTimeoutRef.current);
      if (wsRef.current) {
        wsRef.current.close(1000, 'Client unmounted');
        wsRef.current = null;
      }
    };
  }, [token, onTranscript, onAIResponse, onAudio, onTurnComplete, onInterrupted, onError]);

  const startTurn = useCallback((config = {}) => {
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      wsRef.current.send(
        JSON.stringify({
          type: 'start_turn',
          ...config,
        })
      );
      setSessionState('listening');
    }
  }, []);

  const sendAudioChunk = useCallback((blobOrArrayBuffer) => {
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      wsRef.current.send(blobOrArrayBuffer);
    }
  }, []);

  const stopTurn = useCallback(() => {
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      wsRef.current.send(
        JSON.stringify({
          type: 'stop_turn',
        })
      );
      setSessionState('processing');
    }
  }, []);

  /**
   * Barge-in interruption: sends immediate interrupt signal
   */
  const interrupt = useCallback(() => {
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      wsRef.current.send(
        JSON.stringify({
          type: 'interrupt',
        })
      );
      setSessionState('idle');
    }
  }, []);

  const sendTextMessage = useCallback((text, config = {}) => {
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      wsRef.current.send(
        JSON.stringify({
          type: 'text_message',
          text,
          ...config,
        })
      );
      setSessionState('processing');
    }
  }, []);

  return {
    isConnected,
    sessionState,
    startTurn,
    sendAudioChunk,
    stopTurn,
    interrupt,
    sendTextMessage,
  };
}
