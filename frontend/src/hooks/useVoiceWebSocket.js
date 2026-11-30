/**
 * MIRA Frontend - Voice WebSocket Hook
 * Provides bidirectional real-time communication for live speech-to-text,
 * AI responses, synthesized audio playback, and instantaneous barge-in.
 */
import { useState, useRef, useEffect, useCallback } from 'react';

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
      const envWsBase = (import.meta.env.VITE_WS_URL || import.meta.env.VITE_API_URL || '')
        .replace(/\/+$/, '')
        .replace(/^http/, 'ws');
      const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
      const wsBase = envWsBase || `${protocol}//${window.location.host}`;
      const wsUrl = `${wsBase}/ws/voice?token=${token}`;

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
