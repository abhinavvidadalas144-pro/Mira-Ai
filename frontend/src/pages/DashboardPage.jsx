/**
 * MIRA Frontend - Voice Assistant Dashboard Page
 * Core interactive voice application combining:
 * Live Voice Orb, Real-Time Audio Streaming, Instant Barge-In, Multilingual Switching,
 * Conversation History Sidebar, and Transcript View.
 */
import { useState, useEffect, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { api } from '../services/api';
import { useAudioRecorder } from '../hooks/useAudioRecorder';
import { useAudioPlayer } from '../hooks/useAudioPlayer';
import { useVoiceWebSocket } from '../hooks/useVoiceWebSocket';
import VoiceOrb from '../components/VoiceOrb';
import TranscriptView from '../components/TranscriptView';
import {
  MessageSquare,
  Plus,
  Trash2,
  Send,
  Mic,
  Globe,
} from 'lucide-react';

export default function DashboardPage() {
  const { user, token, configuredProviders, hasConfiguredAI } = useAuth();
  const navigate = useNavigate();

  // Active state
  const [conversations, setConversations] = useState([]);
  const [activeConvId, setActiveConvId] = useState(null);
  const [activeConvTitle, setActiveConvTitle] = useState('New Conversation');
  const [messages, setMessages] = useState([]);
  const [selectedLanguage, setSelectedLanguage] = useState('en'); // 'en', 'hi', 'te'
  const [selectedVoice, setSelectedVoice] = useState('en_US-amy-medium');
  const [textInput, setTextInput] = useState('');
  const [assistantState, setAssistantState] = useState('idle'); // idle, listening, processing, speaking
  const [errorBanner, setErrorBanner] = useState('');

  // Audio Hooks
  const { isPlaying, playBase64, stop: stopAudio } = useAudioPlayer();

  // Load conversations on mount
  const loadConversations = useCallback(async () => {
    try {
      const list = await api.listConversations();
      setConversations(list || []);
      if (list && list.length > 0 && !activeConvId) {
        setActiveConvId(list[0].id);
        setActiveConvTitle(list[0].title);
      }
    } catch (err) {
      console.warn('Failed to load conversations:', err);
    }
  }, [activeConvId]);

  // Load active conversation details
  const loadActiveConversation = useCallback(async (id) => {
    if (!id) {
      setMessages([]);
      return;
    }
    try {
      const detail = await api.getConversation(id);
      setActiveConvTitle(detail.title || 'Conversation');
      setMessages(detail.messages || []);
    } catch (err) {
      console.warn('Failed to fetch conversation detail:', err);
    }
  }, []);

  useEffect(() => {
    loadConversations();
  }, [loadConversations]);

  useEffect(() => {
    if (activeConvId) {
      loadActiveConversation(activeConvId);
    }
  }, [activeConvId, loadActiveConversation]);

  // Sync assistantState with audio playback
  useEffect(() => {
    if (isPlaying) {
      setAssistantState('speaking');
    } else if (assistantState === 'speaking') {
      setAssistantState('idle');
    }
  }, [isPlaying]);

  // If user has not configured any AI key yet, redirect to onboarding
  useEffect(() => {
    if (user && !hasConfiguredAI) {
      navigate('/onboarding');
    }
  }, [user, hasConfiguredAI, navigate]);

  // WebSocket Callbacks
  const handleWSTranscript = useCallback((data) => {
    setMessages((prev) => [
      ...prev,
      {
        id: data.message_id || `u-${Date.now()}`,
        sender: 'user',
        text: data.text,
        language: data.language,
        created_at: new Date().toISOString(),
      },
    ]);
  }, []);

  const handleWSAIResponse = useCallback((data) => {
    setMessages((prev) => [
      ...prev,
      {
        id: data.message_id || `m-${Date.now()}`,
        sender: 'mira',
        text: data.text,
        language: selectedLanguage,
        created_at: new Date().toISOString(),
      },
    ]);
  }, [selectedLanguage]);

  const handleWSAudio = useCallback(
    (data) => {
      if (data.data) {
        setAssistantState('speaking');
        playBase64(data.data, () => {
          setAssistantState('idle');
        });
      }
    },
    [playBase64]
  );

  const handleWSTurnComplete = useCallback(
    (data) => {
      if (data.conversation_id && data.conversation_id !== activeConvId) {
        setActiveConvId(data.conversation_id);
        setActiveConvTitle(data.conversation_title || 'Conversation');
        loadConversations();
      }
    },
    [activeConvId, loadConversations]
  );

  const handleWSInterrupted = useCallback(() => {
    stopAudio();
    setAssistantState('idle');
  }, [stopAudio]);

  const handleWSError = useCallback((msg) => {
    setErrorBanner(msg);
    setAssistantState('idle');
  }, []);

  // Initialize Voice WebSocket Hook
  const {
    isConnected: isWsConnected,
    startTurn: wsStartTurn,
    sendAudioChunk: wsSendAudioChunk,
    stopTurn: wsStopTurn,
    interrupt: wsInterrupt,
  } = useVoiceWebSocket({
    token,
    onTranscript: handleWSTranscript,
    onAIResponse: handleWSAIResponse,
    onAudio: handleWSAudio,
    onTurnComplete: handleWSTurnComplete,
    onInterrupted: handleWSInterrupted,
    onError: handleWSError,
  });

  // Audio Recorder Hook
  const {
    audioLevel,
    startRecording,
    stopRecording,
  } = useAudioRecorder({
    onChunkAvailable: (chunk) => {
      if (isWsConnected) {
        wsSendAudioChunk(chunk);
      }
    },
  });

  // Toggle Speaking / Recording
  const handleToggleRecord = async () => {
    setErrorBanner('');

    // If currently speaking or thinking, click acts as instant interruption
    if (assistantState === 'speaking' || assistantState === 'processing') {
      handleInterrupt();
      return;
    }

    if (assistantState === 'listening') {
      // User finished speaking!
      setAssistantState('processing');
      const audioBlob = await stopRecording();

      if (isWsConnected) {
        wsStopTurn();
      } else {
        // HTTP Fallback pipeline
        if (audioBlob && audioBlob.size > 0) {
          try {
            const res = await api.sendVoiceTurn(audioBlob, {
              conversationId: activeConvId,
              language: selectedLanguage,
              voice: selectedVoice,
            });

            if (!res.is_empty) {
              setMessages((prev) => [
                ...prev,
                {
                  id: res.user_message_id,
                  sender: 'user',
                  text: res.user_transcript,
                  language: res.user_language,
                  created_at: new Date().toISOString(),
                },
                {
                  id: res.mira_message_id,
                  sender: 'mira',
                  text: res.mira_response_text,
                  language: res.user_language,
                  created_at: new Date().toISOString(),
                },
              ]);

              if (res.conversation_id && res.conversation_id !== activeConvId) {
                setActiveConvId(res.conversation_id);
                setActiveConvTitle(res.conversation_title);
                loadConversations();
              }

              if (res.mira_audio_base64) {
                setAssistantState('speaking');
                playBase64(res.mira_audio_base64, () => {
                  setAssistantState('idle');
                });
              } else {
                setAssistantState('idle');
              }
            } else {
              setAssistantState('idle');
            }
          } catch (err) {
            setErrorBanner(err.message || 'Voice turn processing failed.');
            setAssistantState('idle');
          }
        } else {
          setAssistantState('idle');
        }
      }
    } else {
      // Start recording
      stopAudio();
      try {
        await startRecording();
        setAssistantState('listening');

        if (isWsConnected) {
          wsStartTurn({
            conversation_id: activeConvId,
            language: selectedLanguage,
            voice: selectedVoice,
          });
        }
      } catch (err) {
        console.error('Audio recorder error:', err);
        setErrorBanner('Could not access microphone. Please check browser permissions.');
        setAssistantState('idle');
      }
    }
  };

  /**
   * Instant Barge-In (Interruption)
   */
  const handleInterrupt = () => {
    stopAudio();
    if (isWsConnected) {
      wsInterrupt();
    }
    setAssistantState('idle');
  };

  // Replay a previous MIRA message audio
  const handleReplayAudio = async (msg) => {
    try {
      const res = await api.synthesizeSpeechJson(
        msg.text,
        selectedVoice,
        msg.language || selectedLanguage
      );
      if (res.audio_base64) {
        setAssistantState('speaking');
        playBase64(res.audio_base64, () => {
          setAssistantState('idle');
        });
      }
    } catch (err) {
      console.error('Replay error:', err);
      setErrorBanner('Speech replay synthesis failed.');
    }
  };

  // Send Text Query Fallback
  const handleSendText = async (e) => {
    e?.preventDefault();
    const text = textInput.trim();
    if (!text || assistantState === 'processing') return;

    setTextInput('');
    setErrorBanner('');
    stopAudio();
    setAssistantState('processing');

    // Add optimistic user message
    const tempUserId = `u-${Date.now()}`;
    setMessages((prev) => [
      ...prev,
      {
        id: tempUserId,
        sender: 'user',
        text,
        language: selectedLanguage,
        created_at: new Date().toISOString(),
      },
    ]);

    try {
      let targetConvId = activeConvId;
      if (!targetConvId) {
        const newConv = await api.createConversation('New Conversation', selectedLanguage);
        targetConvId = newConv.id;
        setActiveConvId(newConv.id);
        setActiveConvTitle(newConv.title);
        loadConversations();
      }

      const res = await api.sendTextTurn(targetConvId, text, {
        language: selectedLanguage,
        voice: selectedVoice,
      });

      setMessages((prev) => [
        ...prev,
        {
          id: res.mira_message_id,
          sender: 'mira',
          text: res.mira_response_text,
          language: selectedLanguage,
          created_at: new Date().toISOString(),
        },
      ]);

      if (res.mira_audio_base64) {
        setAssistantState('speaking');
        playBase64(res.mira_audio_base64, () => {
          setAssistantState('idle');
        });
      } else {
        setAssistantState('idle');
      }
    } catch (err) {
      setErrorBanner(err.message || 'Failed to process message.');
      setAssistantState('idle');
    }
  };

  // Create fresh conversation
  const handleNewConversation = async () => {
    stopAudio();
    setAssistantState('idle');
    try {
      const conv = await api.createConversation('New Conversation', selectedLanguage);
      setConversations((prev) => [conv, ...prev]);
      setActiveConvId(conv.id);
      setActiveConvTitle(conv.title);
      setMessages([]);
    } catch (err) {
      console.error('New conversation error:', err);
      setErrorBanner('Could not create new conversation.');
    }
  };

  // Delete conversation
  const handleDeleteConversation = async (e, id) => {
    e.stopPropagation();
    try {
      await api.deleteConversation(id);
      const remaining = conversations.filter((c) => c.id !== id);
      setConversations(remaining);
      if (activeConvId === id) {
        if (remaining.length > 0) {
          setActiveConvId(remaining[0].id);
        } else {
          setActiveConvId(null);
          setActiveConvTitle('New Conversation');
          setMessages([]);
        }
      }
    } catch (err) {
      console.error('Delete conversation error:', err);
      setErrorBanner('Failed to delete conversation.');
    }
  };

  const activeProvider = configuredProviders[0];

  return (
    <div className="dashboard-page">
      {/* Left Sidebar: Conversation History */}
      <aside className="dashboard-sidebar">
        <div className="sidebar-header">
          <button
            type="button"
            className="btn-new-conversation"
            onClick={handleNewConversation}
          >
            <Plus size={16} />
            <span>New Conversation</span>
          </button>
        </div>

        <div className="conversation-list">
          <div className="list-heading">Recent Conversations</div>
          {conversations.length === 0 ? (
            <div className="no-conversations">No conversations yet</div>
          ) : (
            conversations.map((c) => (
              <div
                key={c.id}
                className={`conversation-item ${activeConvId === c.id ? 'active' : ''}`}
                onClick={() => {
                  stopAudio();
                  setActiveConvId(c.id);
                }}
              >
                <div className="conv-item-icon">
                  <MessageSquare size={16} />
                </div>
                <div className="conv-item-info">
                  <span className="conv-title">{c.title || 'Untitled'}</span>
                  <span className="conv-date">
                    {new Date(c.updated_at || c.created_at).toLocaleDateString([], {
                      month: 'short',
                      day: 'numeric',
                    })}
                  </span>
                </div>
                <button
                  type="button"
                  className="btn-delete-conv"
                  onClick={(e) => handleDeleteConversation(e, c.id)}
                  title="Delete conversation"
                >
                  <Trash2 size={14} />
                </button>
              </div>
            ))
          )}
        </div>

        {/* Sidebar Footer */}
        <div className="sidebar-footer">
          <div className="active-provider-pill">
            <span className="live-indicator-dot" />
            <span className="provider-name">
              {activeProvider?.provider?.toUpperCase() || 'Groq'}
            </span>
            <span className="model-name">
              {activeProvider?.selected_model?.split('/').pop() || 'LLaMA 3.3'}
            </span>
          </div>
        </div>
      </aside>

      {/* Main Assistant Content Area */}
      <main className="dashboard-main">
        {/* Top Control Bar */}
        <div className="assistant-top-bar">
          <div className="top-title-area">
            <h2 className="current-conv-title">{activeConvTitle}</h2>
            <div className="connection-status-pill">
              <span className={`ws-dot ${isWsConnected ? 'connected' : 'disconnected'}`} />
              <span>{isWsConnected ? 'WebSocket Live' : 'HTTP Sync'}</span>
            </div>
          </div>

          <div className="top-controls-area">
            {/* Multilingual Selector */}
            <div className="language-selector">
              <Globe size={15} />
              <select
                value={selectedLanguage}
                onChange={(e) => {
                  setSelectedLanguage(e.target.value);
                  // Automatically align Piper voice with language
                  if (e.target.value === 'hi' || e.target.value === 'te') {
                    setSelectedVoice('hi_IN-priyamvada-medium');
                  } else {
                    setSelectedVoice('en_US-amy-medium');
                  }
                }}
                className="select-lang"
              >
                <option value="en">English (US)</option>
                <option value="hi">हिन्दी (Hindi)</option>
                <option value="te">తెలుగు (Telugu)</option>
              </select>
            </div>
          </div>
        </div>

        {/* Error Alert Banner */}
        {errorBanner && (
          <div className="dashboard-error-banner">
            <span>{errorBanner}</span>
            <button onClick={() => setErrorBanner('')}>×</button>
          </div>
        )}

        {/* Central Voice Stage */}
        <div className="assistant-stage">
          <VoiceOrb
            state={assistantState}
            audioLevel={audioLevel}
            onToggleRecord={handleToggleRecord}
            onInterrupt={handleInterrupt}
          />
        </div>

        {/* Conversation Transcript Feed */}
        <div className="assistant-transcript-container">
          <TranscriptView
            messages={messages}
            onReplayAudio={handleReplayAudio}
            activeVoice={selectedVoice}
          />
        </div>

        {/* Bottom Fallback Text Chat Bar */}
        <div className="assistant-input-footer">
          <form onSubmit={handleSendText} className="input-form">
            <button
              type="button"
              className={`btn-input-mic ${assistantState === 'listening' ? 'active' : ''}`}
              onClick={handleToggleRecord}
              title="Speak with MIRA"
            >
              <Mic size={18} />
            </button>
            <input
              type="text"
              placeholder="Or type a message to MIRA..."
              value={textInput}
              onChange={(e) => setTextInput(e.target.value)}
              disabled={assistantState === 'processing'}
            />
            <button
              type="submit"
              className="btn-send-message"
              disabled={!textInput.trim() || assistantState === 'processing'}
              title="Send text message"
            >
              <Send size={16} />
            </button>
          </form>
        </div>
      </main>
    </div>
  );
}
