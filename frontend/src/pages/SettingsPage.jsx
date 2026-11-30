/**
 * MIRA Frontend - User & Assistant Settings Page
 * Manage personal AI keys (Groq, Gemini, OpenRouter), Piper TTS voices & speed, and account.
 */
import { useState, useEffect } from 'react';
import { useAuth } from '../context/AuthContext';
import { api } from '../services/api';
import { useAudioPlayer } from '../hooks/useAudioPlayer';
import {
  Key,
  Volume2,
  User,
  CheckCircle2,
  AlertCircle,
  ExternalLink,
  Trash2,
  Play,
  Cpu,
} from 'lucide-react';

const PROVIDER_LINKS = {
  groq: 'https://console.groq.com/keys',
  gemini: 'https://aistudio.google.com/app/apikey',
  openrouter: 'https://openrouter.ai/keys',
};

function getFormattedStatus(result, errorText) {
  if (result?.success) {
    return 'Connection successful.';
  }
  const text = (result?.message || errorText || '').toLowerCase();
  const status = result?.status || '';

  if (
    status === 'auth_failed' ||
    text.includes('invalid') ||
    text.includes('rejected') ||
    text.includes('401') ||
    text.includes('unauthorized') ||
    text.includes('key not valid')
  ) {
    return 'Invalid API key.';
  }
  if (
    status === 'quota_exceeded' ||
    text.includes('quota') ||
    text.includes('rate limit') ||
    text.includes('429') ||
    text.includes('402') ||
    text.includes('resource_exhausted')
  ) {
    return 'API quota exceeded.';
  }
  if (
    status === 'timeout' ||
    text.includes('timeout') ||
    text.includes('network') ||
    text.includes('504') ||
    text.includes('gateway')
  ) {
    return 'Provider temporarily unavailable.';
  }
  if (
    status === 'no_compatible_models' ||
    status === 'model_unavailable' ||
    text.includes('no compatible') ||
    text.includes('no active models')
  ) {
    return 'No compatible models available.';
  }
  return result?.message || errorText || 'Connection test failed.';
}

export default function SettingsPage() {
  const { user, refreshUser, logout } = useAuth();
  const { isPlaying, playBase64, stop: stopAudio } = useAudioPlayer();

  const [activeTab, setActiveTab] = useState('providers'); // 'providers' | 'voice' | 'account'
  const [providersCatalog, setProvidersCatalog] = useState([]);
  const [savedConfigs, setSavedConfigs] = useState([]);

  // Provider configuration form state
  const [selectedProvider, setSelectedProvider] = useState('groq');
  const [apiKeyInput, setApiKeyInput] = useState('');
  const [testedModel, setTestedModel] = useState('');
  const [testResult, setTestResult] = useState(null);
  const [isTesting, setIsTesting] = useState(false);
  const [testingStatus, setTestingStatus] = useState('');
  const [isSaving, setIsSaving] = useState(false);
  const [statusMessage, setStatusMessage] = useState({ type: '', text: '' });

  // Voice settings state
  const [selectedVoice, setSelectedVoice] = useState('en_US-amy-medium');
  const [voiceSpeed, setVoiceSpeed] = useState(1.0);
  const [isTestingVoice, setIsTestingVoice] = useState(false);

  // Load initial settings data
  useEffect(() => {
    async function fetchCatalogAndConfigs() {
      try {
        const [catRes, confRes] = await Promise.all([
          api.getProviders(),
          api.getSavedAIConfigs(),
        ]);
        const list = Array.isArray(catRes) ? catRes : catRes.providers || [];
        setProvidersCatalog(list);
        setSavedConfigs(confRes || []);
      } catch (err) {
        console.error('Failed to load settings data:', err);
      }
    }
    fetchCatalogAndConfigs();
  }, []);

  // Update provider selection
  const handleProviderChange = (provId) => {
    setSelectedProvider(provId);
    setTestResult(null);
    setTestedModel('');
    setStatusMessage({ type: '', text: '' });
  };

  const handleTestConnection = async () => {
    setStatusMessage({ type: '', text: '' });
    setTestResult(null);

    if (!apiKeyInput.trim()) {
      setStatusMessage({ type: 'error', text: 'Enter an API key to test.' });
      return;
    }

    setIsTesting(true);
    setTestingStatus('Authenticating API key...');

    const timer1 = setTimeout(() => {
      setTestingStatus('Finding an available AI model...');
    }, 600);

    const timer2 = setTimeout(() => {
      setTestingStatus('Testing AI response...');
    }, 1300);

    try {
      const res = await api.testAIConnection(
        selectedProvider,
        apiKeyInput.trim(),
        null
      );
      clearTimeout(timer1);
      clearTimeout(timer2);

      const statusMsg = getFormattedStatus(res);
      setTestResult({
        ...res,
        displayMessage: statusMsg,
      });

      if (res.model || res.recommended_model) {
        setTestedModel(res.model || res.recommended_model);
      }
    } catch (err) {
      clearTimeout(timer1);
      clearTimeout(timer2);
      const errText = err.message || '';
      const statusMsg = getFormattedStatus(null, errText);
      setTestResult({
        success: false,
        displayMessage: statusMsg,
      });
    } finally {
      setIsTesting(false);
      setTestingStatus('');
    }
  };

  const handleSaveConfig = async () => {
    setStatusMessage({ type: '', text: '' });

    if (!apiKeyInput.trim()) {
      setStatusMessage({ type: 'error', text: 'API key is required.' });
      return;
    }

    try {
      setIsSaving(true);
      await api.saveAIConfig({
        provider: selectedProvider,
        api_key: apiKeyInput.trim(),
        selected_model: testedModel || undefined,
      });

      setStatusMessage({
        type: 'success',
        text: `Configuration for ${selectedProvider.toUpperCase()} saved and encrypted successfully.`,
      });
      setApiKeyInput('');
      setTestResult(null);
      setTestedModel('');

      // Refresh configs
      const updated = await api.getSavedAIConfigs();
      setSavedConfigs(updated || []);
      await refreshUser();
    } catch (err) {
      setStatusMessage({
        type: 'error',
        text: err.message || 'Failed to save configuration.',
      });
    } finally {
      setIsSaving(false);
    }
  };

  const handleDeleteConfig = async (provId) => {
    if (!window.confirm(`Are you sure you want to delete ${provId.toUpperCase()} configuration?`)) {
      return;
    }
    try {
      await api.deleteAIConfig(provId);
      const updated = await api.getSavedAIConfigs();
      setSavedConfigs(updated || []);
      await refreshUser();
      setStatusMessage({
        type: 'success',
        text: `Configuration for ${provId.toUpperCase()} removed.`,
      });
    } catch (err) {
      setStatusMessage({
        type: 'error',
        text: err.message || 'Failed to delete configuration.',
      });
    }
  };

  const handleTestVoiceAudio = async () => {
    stopAudio();
    try {
      setIsTestingVoice(true);
      const sampleText =
        selectedVoice === 'hi_IN-priyamvada-medium'
          ? 'नमस्ते! मैं मीरा हूँ, आपकी आवाज़ सहायक।'
          : 'Hello! I am MIRA, your intelligent personal voice assistant.';

      const lang = selectedVoice === 'hi_IN-priyamvada-medium' ? 'hi' : 'en';

      const res = await api.synthesizeSpeechJson(
        sampleText,
        selectedVoice,
        lang,
        voiceSpeed
      );

      if (res.audio_base64) {
        playBase64(res.audio_base64, () => {
          setIsTestingVoice(false);
        });
      }
    } catch (err) {
      alert('Voice synthesis test failed: ' + err.message);
      setIsTestingVoice(false);
    }
  };

  return (
    <div className="settings-page">
      <div className="settings-container">
        {/* Settings Header */}
        <div className="settings-header">
          <h1>Settings & Preferences</h1>
          <p>Manage your AI intelligence providers, speech parameters, and account.</p>
        </div>

        {/* Tab Navigation */}
        <div className="settings-tabs">
          <button
            type="button"
            className={`tab-btn ${activeTab === 'providers' ? 'active' : ''}`}
            onClick={() => setActiveTab('providers')}
          >
            <Key size={16} />
            <span>AI Brain & Keys</span>
          </button>
          <button
            type="button"
            className={`tab-btn ${activeTab === 'voice' ? 'active' : ''}`}
            onClick={() => setActiveTab('voice')}
          >
            <Volume2 size={16} />
            <span>Voice & Audio</span>
          </button>
          <button
            type="button"
            className={`tab-btn ${activeTab === 'account' ? 'active' : ''}`}
            onClick={() => setActiveTab('account')}
          >
            <User size={16} />
            <span>Account Profile</span>
          </button>
        </div>

        {/* Alert Feedback */}
        {statusMessage.text && (
          <div className={`settings-alert ${statusMessage.type}`}>
            {statusMessage.type === 'success' ? (
              <CheckCircle2 size={16} />
            ) : (
              <AlertCircle size={16} />
            )}
            <span>{statusMessage.text}</span>
          </div>
        )}

        {/* TAB 1: AI Brain & Keys */}
        {activeTab === 'providers' && (
          <div className="tab-content">
            {/* Active Configured Providers Table */}
            <div className="settings-card">
              <h2 className="card-title">Configured AI Providers</h2>
              <p className="card-desc">
                API keys are Fernet-encrypted (AES-128-CBC) at rest on your laptop. Plaintext keys
                are never exposed.
              </p>

              {savedConfigs.length === 0 ? (
                <div className="no-configs-notice">
                  <AlertCircle size={16} />
                  <span>No AI providers configured yet. Set up a provider below.</span>
                </div>
              ) : (
                <div className="saved-configs-table">
                  {savedConfigs.map((cfg) => (
                    <div key={cfg.id} className="saved-config-row">
                      <div className="config-info">
                        <span className="config-provider-badge">
                          {cfg.provider.toUpperCase()}
                        </span>
                        <span className="config-preview">
                          Key: <code>{cfg.key_preview}</code>
                        </span>
                      </div>
                      <button
                        type="button"
                        className="btn-delete-key"
                        onClick={() => handleDeleteConfig(cfg.provider)}
                        title="Delete key"
                      >
                        <Trash2 size={15} />
                      </button>
                    </div>
                  ))}
                </div>
              )}
            </div>

            {/* Add / Update Provider Form */}
            <div className="settings-card">
              <h2 className="card-title">Add or Update Provider Key</h2>

              <div className="form-group">
                <label>Select Provider</label>
                <div className="provider-select-row">
                  {providersCatalog.map((p) => (
                    <button
                      key={p.id}
                      type="button"
                      className={`provider-chip ${selectedProvider === p.id ? 'active' : ''}`}
                      onClick={() => handleProviderChange(p.id)}
                    >
                      {p.name}
                    </button>
                  ))}
                </div>
              </div>

              <div className="provider-key-help">
                <a
                  href={PROVIDER_LINKS[selectedProvider]}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="get-key-link"
                >
                  <span>Get your {selectedProvider.toUpperCase()} API key</span>
                  <ExternalLink size={13} />
                </a>
              </div>

              <div className="form-group">
                <label htmlFor="apiKeyInput">API Key</label>
                <input
                  id="apiKeyInput"
                  type="password"
                  placeholder={`Paste your ${selectedProvider.toUpperCase()} API key here...`}
                  value={apiKeyInput}
                  onChange={(e) => setApiKeyInput(e.target.value)}
                />
              </div>

              {/* Action Buttons */}
              <div className="settings-actions-row">
                <button
                  type="button"
                  className="btn-test-connection"
                  onClick={handleTestConnection}
                  disabled={isTesting || !apiKeyInput.trim()}
                >
                  <Cpu size={16} />
                  <span>{isTesting ? (testingStatus || 'Testing connection...') : 'Test Connection'}</span>
                </button>

                <button
                  type="button"
                  className="btn-save-primary"
                  onClick={handleSaveConfig}
                  disabled={isSaving || !apiKeyInput.trim()}
                >
                  <Key size={16} />
                  <span>{isSaving ? 'Encrypting...' : 'Save Configuration'}</span>
                </button>
              </div>

              {/* Test Result */}
              {testResult && (
                <div
                  className={`test-result-badge ${
                    testResult.success ? 'success' : 'failure'
                  }`}
                  style={{ marginTop: '1rem' }}
                >
                  {testResult.success ? (
                    <>
                      <CheckCircle2 size={16} />
                      <span>{testResult.displayMessage || 'Connection successful.'}</span>
                    </>
                  ) : (
                    <>
                      <AlertCircle size={16} />
                      <span>{testResult.displayMessage || 'Connection test failed.'}</span>
                    </>
                  )}
                </div>
              )}
            </div>
          </div>
        )}

        {/* TAB 2: Voice & Audio */}
        {activeTab === 'voice' && (
          <div className="tab-content">
            <div className="settings-card">
              <h2 className="card-title">Piper Text-to-Speech Engine</h2>
              <p className="card-desc">
                Piper runs locally on backend CPU with ONNX models. Female voices are optimized
                for low latency speech generation.
              </p>

              <div className="form-group">
                <label>Female Voice Model</label>
                <div className="voice-options-grid">
                  <div
                    className={`voice-card ${
                      selectedVoice === 'en_US-amy-medium' ? 'selected' : ''
                    }`}
                    onClick={() => setSelectedVoice('en_US-amy-medium')}
                  >
                    <div className="voice-card-header">
                      <span className="voice-name">Amy (Medium)</span>
                      <span className="voice-lang-tag">English (US)</span>
                    </div>
                    <p className="voice-desc">
                      Warm, natural female voice with clear articulation.
                    </p>
                  </div>

                  <div
                    className={`voice-card ${
                      selectedVoice === 'hi_IN-priyamvada-medium' ? 'selected' : ''
                    }`}
                    onClick={() => setSelectedVoice('hi_IN-priyamvada-medium')}
                  >
                    <div className="voice-card-header">
                      <span className="voice-name">Priyamvada (Medium)</span>
                      <span className="voice-lang-tag">हिन्दी / Indic</span>
                    </div>
                    <p className="voice-desc">
                      Fluent Hindi and Indic female voice model.
                    </p>
                  </div>
                </div>
              </div>

              {/* Voice Speed Slider */}
              <div className="form-group">
                <div className="slider-label-row">
                  <label htmlFor="voiceSpeed">Speech Rate / Speed</label>
                  <span className="slider-value">{voiceSpeed.toFixed(1)}x</span>
                </div>
                <input
                  id="voiceSpeed"
                  type="range"
                  min="0.7"
                  max="1.5"
                  step="0.1"
                  value={voiceSpeed}
                  onChange={(e) => setVoiceSpeed(parseFloat(e.target.value))}
                  className="range-slider"
                />
              </div>

              {/* Preview Voice Button */}
              <div className="voice-test-row">
                <button
                  type="button"
                  className="btn-test-voice"
                  onClick={handleTestVoiceAudio}
                  disabled={isTestingVoice || isPlaying}
                >
                  <Play size={16} fill="currentColor" />
                  <span>
                    {isTestingVoice || isPlaying ? 'Playing Voice Sample...' : 'Test Voice Audio'}
                  </span>
                </button>
              </div>
            </div>
          </div>
        )}

        {/* TAB 3: Account Profile */}
        {activeTab === 'account' && (
          <div className="tab-content">
            <div className="settings-card">
              <h2 className="card-title">User Account Details</h2>
              <div className="account-details-grid">
                <div className="account-field">
                  <span className="field-label">Username</span>
                  <span className="field-val">{user?.username}</span>
                </div>
                <div className="account-field">
                  <span className="field-label">Email Address</span>
                  <span className="field-val">{user?.email}</span>
                </div>
                <div className="account-field">
                  <span className="field-label">User ID</span>
                  <span className="field-val"><code>{user?.id}</code></span>
                </div>
                <div className="account-field">
                  <span className="field-label">Account Status</span>
                  <span className="field-val active-status">Active</span>
                </div>
              </div>

              <div className="account-logout-row">
                <button
                  type="button"
                  className="btn-danger-logout"
                  onClick={logout}
                >
                  Sign Out of MIRA
                </button>
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
