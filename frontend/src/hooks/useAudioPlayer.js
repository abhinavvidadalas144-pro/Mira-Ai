/**
 * MIRA Frontend - Audio Player Hook
 * Manages audio playback for synthesized Piper TTS speech with instant barge-in cancellation.
 */
import { useState, useRef, useCallback, useEffect } from 'react';

export function useAudioPlayer() {
  const [isPlaying, setIsPlaying] = useState(false);
  const audioRef = useRef(null);
  const onEndedCallbackRef = useRef(null);

  useEffect(() => {
    const audio = new Audio();
    audioRef.current = audio;

    const handleEnded = () => {
      setIsPlaying(false);
      if (onEndedCallbackRef.current) {
        onEndedCallbackRef.current();
        onEndedCallbackRef.current = null;
      }
    };

    const handleError = (e) => {
      console.warn('Audio playback error:', e);
      setIsPlaying(false);
      if (onEndedCallbackRef.current) {
        onEndedCallbackRef.current();
        onEndedCallbackRef.current = null;
      }
    };

    audio.addEventListener('ended', handleEnded);
    audio.addEventListener('error', handleError);

    return () => {
      audio.removeEventListener('ended', handleEnded);
      audio.removeEventListener('error', handleError);
      audio.pause();
      audio.src = '';
    };
  }, []);

  const playBase64 = useCallback((base64Wav, onEnded) => {
    const audio = audioRef.current;
    if (!audio || !base64Wav) return;

    // Halt previous playback if any
    audio.pause();
    audio.currentTime = 0;

    onEndedCallbackRef.current = onEnded || null;
    audio.src = `data:audio/wav;base64,${base64Wav}`;

    audio
      .play()
      .then(() => {
        setIsPlaying(true);
      })
      .catch((err) => {
        console.warn('Audio auto-play failed or was interrupted:', err);
        setIsPlaying(false);
      });
  }, []);

  /**
   * Barge-in interruption: immediately halts playback
   */
  const stop = useCallback(() => {
    const audio = audioRef.current;
    if (audio) {
      audio.pause();
      audio.currentTime = 0;
      audio.src = '';
    }
    setIsPlaying(false);
    if (onEndedCallbackRef.current) {
      onEndedCallbackRef.current();
      onEndedCallbackRef.current = null;
    }
  }, []);

  return {
    isPlaying,
    playBase64,
    stop,
  };
}
