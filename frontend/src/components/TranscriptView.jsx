/**
 * MIRA Frontend - Conversation Transcript View
 * Displays messages, user transcripts with language tags, and MIRA spoken responses with audio replay.
 */
import { useEffect, useRef } from 'react';
import { Sparkles, User, Volume2 } from 'lucide-react';

export default function TranscriptView({
  messages = [],
  onReplayAudio,
}) {
  const scrollEndRef = useRef(null);

  // Auto-scroll on new messages
  useEffect(() => {
    scrollEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  const getLanguageLabel = (lang) => {
    if (!lang) return 'EN';
    const code = lang.toLowerCase();
    if (code === 'hi') return 'हिन्दी';
    if (code === 'te') return 'తెలుగు';
    return 'English';
  };

  if (messages.length === 0) {
    return (
      <div className="transcript-empty-state">
        <div className="empty-icon-wrapper">
          <Sparkles size={32} className="empty-sparkle" />
        </div>
        <h3>Start a conversation with MIRA</h3>
        <p>
          Speak naturally in English, Hindi, or Telugu. MIRA listens, understands, and replies
          with natural speech.
        </p>
        <div className="starter-suggestions">
          <span className="starter-pill">"Hello MIRA, tell me about yourself."</span>
          <span className="starter-pill">"आप कैसी हैं, मीरा?"</span>
          <span className="starter-pill">"మీరు నాకు ఎలా సహాయం చేయగలరు?"</span>
        </div>
      </div>
    );
  }

  return (
    <div className="transcript-container">
      <div className="transcript-feed">
        {messages.map((msg, index) => {
          const isUser = msg.sender === 'user';
          return (
            <div
              key={msg.id || index}
              className={`transcript-message-row ${isUser ? 'user-row' : 'mira-row'}`}
            >
              {/* Avatar */}
              <div className="message-avatar">
                {isUser ? (
                  <div className="avatar-user">
                    <User size={16} />
                  </div>
                ) : (
                  <div className="avatar-mira">
                    <Sparkles size={16} />
                  </div>
                )}
              </div>

              {/* Message Bubble */}
              <div className="message-bubble-wrapper">
                <div className="message-header">
                  <span className="message-sender-name">
                    {isUser ? 'You' : 'MIRA'}
                  </span>
                  {msg.language && (
                    <span className="message-lang-badge">
                      {getLanguageLabel(msg.language)}
                    </span>
                  )}
                  {msg.created_at && (
                    <span className="message-time">
                      {new Date(msg.created_at).toLocaleTimeString([], {
                        hour: '2-digit',
                        minute: '2-digit',
                      })}
                    </span>
                  )}
                </div>

                <div className="message-content">
                  <p>{msg.text}</p>
                </div>

                {/* MIRA Audio Replay Button */}
                {!isUser && onReplayAudio && (
                  <div className="message-footer">
                    <button
                      type="button"
                      className="btn-replay-audio"
                      onClick={() => onReplayAudio(msg)}
                      title="Listen to this response again"
                    >
                      <Volume2 size={14} />
                      <span>Listen</span>
                    </button>
                  </div>
                )}
              </div>
            </div>
          );
        })}
        <div ref={scrollEndRef} />
      </div>
    </div>
  );
}
