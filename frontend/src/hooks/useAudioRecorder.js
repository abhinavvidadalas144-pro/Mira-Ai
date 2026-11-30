/**
 * MIRA Frontend - Audio Recorder Hook
 * Captures microphone audio using MediaRecorder and provides real-time audio volume levels
 * for orb visualizer animations.
 */
import { useState, useRef, useCallback, useEffect } from 'react';

export function useAudioRecorder({ onChunkAvailable } = {}) {
  const [isRecording, setIsRecording] = useState(false);
  const [audioLevel, setAudioLevel] = useState(0); // 0.0 to 1.0 for UI pulsation
  const [error, setError] = useState(null);

  const mediaRecorderRef = useRef(null);
  const audioContextRef = useRef(null);
  const analyserRef = useRef(null);
  const animFrameRef = useRef(null);
  const chunksRef = useRef([]);

  // Cleanup audio tracks on unmount
  useEffect(() => {
    return () => {
      if (animFrameRef.current) cancelAnimationFrame(animFrameRef.current);
      if (audioContextRef.current && audioContextRef.current.state !== 'closed') {
        audioContextRef.current.close().catch(() => {});
      }
    };
  }, []);

  const startRecording = useCallback(async () => {
    setError(null);
    chunksRef.current = [];

    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          channelCount: 1,
          sampleRate: 16000,
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true,
        },
      });

      // Setup audio analyzer for volume visualization
      try {
        const AudioContextClass = window.AudioContext || window.webkitAudioContext;
        const ctx = new AudioContextClass();
        const source = ctx.createMediaStreamSource(stream);
        const analyser = ctx.createAnalyser();
        analyser.fftSize = 256;
        source.connect(analyser);

        audioContextRef.current = ctx;
        analyserRef.current = analyser;

        const pcmData = new Uint8Array(analyser.frequencyBinCount);
        const updateLevel = () => {
          if (!analyserRef.current) return;
          analyserRef.current.getByteFrequencyData(pcmData);
          let sum = 0;
          for (let i = 0; i < pcmData.length; i++) {
            sum += pcmData[i];
          }
          const avg = sum / pcmData.length;
          setAudioLevel(Math.min(1.0, avg / 128)); // Normalized 0-1
          animFrameRef.current = requestAnimationFrame(updateLevel);
        };
        updateLevel();
      } catch (err) {
        console.warn('Audio visualization context unavailable:', err);
      }

      // Check supported mime types
      let mimeType = 'audio/webm;codecs=opus';
      if (!MediaRecorder.isTypeSupported(mimeType)) {
        mimeType = MediaRecorder.isTypeSupported('audio/webm')
          ? 'audio/webm'
          : MediaRecorder.isTypeSupported('audio/ogg')
          ? 'audio/ogg'
          : '';
      }

      const recorder = new MediaRecorder(stream, mimeType ? { mimeType } : undefined);

      recorder.ondataavailable = (event) => {
        if (event.data && event.data.size > 0) {
          chunksRef.current.push(event.data);
          if (onChunkAvailable) {
            onChunkAvailable(event.data);
          }
        }
      };

      recorder.onstart = () => {
        setIsRecording(true);
      };

      recorder.start(100); // 100ms chunk timeslices for streaming
      mediaRecorderRef.current = recorder;
    } catch (err) {
      console.error('Microphone access failed:', err);
      setError(err.message || 'Microphone access denied or unavailable.');
      setIsRecording(false);
      throw err;
    }
  }, [onChunkAvailable]);

  const stopRecording = useCallback(() => {
    return new Promise((resolve) => {
      const recorder = mediaRecorderRef.current;
      if (!recorder || recorder.state === 'inactive') {
        setIsRecording(false);
        setAudioLevel(0);
        resolve(null);
        return;
      }

      recorder.onstop = () => {
        // Stop all tracks to turn off the microphone hardware indicator
        if (recorder.stream) {
          recorder.stream.getTracks().forEach((track) => track.stop());
        }

        if (animFrameRef.current) cancelAnimationFrame(animFrameRef.current);
        if (audioContextRef.current && audioContextRef.current.state !== 'closed') {
          audioContextRef.current.close().catch(() => {});
        }

        setIsRecording(false);
        setAudioLevel(0);

        const mime = recorder.mimeType || 'audio/webm';
        const fullBlob = new Blob(chunksRef.current, { type: mime });
        chunksRef.current = [];
        resolve(fullBlob);
      };

      recorder.stop();
    });
  }, []);

  return {
    isRecording,
    audioLevel,
    error,
    startRecording,
    stopRecording,
  };
}
