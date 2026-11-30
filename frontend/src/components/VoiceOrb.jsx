/**
 * MIRA Frontend - Voice Orb & Interruption Control
 * Interactive centerpiece indicating Assistant state (idle, listening, processing, speaking)
 * with real-time responsive animations and one-click barge-in interruption.
 */
import { Mic, Square, Sparkles, Volume2 } from 'lucide-react';

export default function VoiceOrb({
  state = 'idle', // 'idle' | 'listening' | 'processing' | 'speaking'
  audioLevel = 0, // 0.0 to 1.0 (from microphone)
  onToggleRecord,
  onInterrupt,
  disabled = false,
}) {
  const isListening = state === 'listening';
  const isProcessing = state === 'processing';
  const isSpeaking = state === 'speaking';
  const isBusy = isProcessing || isSpeaking;

  // Scale pulse intensity based on real-time microphone audio level
  const pulseScale = 1 + (audioLevel || 0) * 0.45;

  return (
    <div className="voice-orb-wrapper">
      <div className={`voice-orb-container state-${state}`}>
        {/* Pulsing Aura Rings */}
        <div
          className="orb-aura ring-1"
          style={{
            transform: isListening ? `scale(${pulseScale})` : undefined,
          }}
        />
        <div
          className="orb-aura ring-2"
          style={{
            transform: isListening ? `scale(${pulseScale * 1.15})` : undefined,
          }}
        />

        {/* Central Clickable Orb */}
        <button
          type="button"
          className="voice-orb"
          onClick={onToggleRecord}
          disabled={disabled || isProcessing}
          aria-label={
            isListening
              ? 'Stop speaking'
              : isSpeaking
              ? 'Interrupt MIRA'
              : 'Start speaking with MIRA'
          }
        >
          {isListening ? (
            <div className="orb-icon listening">
              <Mic size={36} className="mic-active-svg" />
            </div>
          ) : isProcessing ? (
            <div className="orb-icon processing">
              <Sparkles size={36} className="spin-svg" />
            </div>
          ) : isSpeaking ? (
            <div className="orb-icon speaking">
              <Volume2 size={36} className="volume-pulse-svg" />
            </div>
          ) : (
            <div className="orb-icon idle">
              <Mic size={36} />
            </div>
          )}
        </button>
      </div>

      {/* Dynamic Status Text & Soundwave */}
      <div className="voice-status-section">
        {isListening && (
          <div className="status-label listening">
            <span className="live-dot" />
            <span>Listening to your voice... (Click to finish)</span>
          </div>
        )}

        {isProcessing && (
          <div className="status-label processing">
            <span className="thinking-dots">
              <span>.</span>
              <span>.</span>
              <span>.</span>
            </span>
            <span>MIRA is thinking</span>
          </div>
        )}

        {isSpeaking && (
          <div className="status-label speaking">
            <div className="soundwave-bars">
              <span className="bar b1" />
              <span className="bar b2" />
              <span className="bar b3" />
              <span className="bar b4" />
              <span className="bar b5" />
            </div>
            <span>MIRA is speaking</span>
          </div>
        )}

        {!isListening && !isProcessing && !isSpeaking && (
          <div className="status-label idle">
            <span>Tap the orb or press Space to speak with MIRA</span>
          </div>
        )}

        {/* Barge-In (Interruption) Button: appears whenever MIRA is speaking or processing */}
        {isBusy && onInterrupt && (
          <button
            type="button"
            className="btn-interrupt"
            onClick={onInterrupt}
            title="Interrupt MIRA (Barge-in)"
          >
            <Square size={14} fill="currentColor" />
            <span>Interrupt MIRA</span>
          </button>
        )}
      </div>
    </div>
  );
}
