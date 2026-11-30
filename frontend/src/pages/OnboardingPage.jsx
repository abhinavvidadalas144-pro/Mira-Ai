/**
 * MIRA Frontend - AI Provider Onboarding Page
 * Guides users to connect their personal API key (Groq, Gemini, OpenRouter)
 * with live connection testing and Fernet encryption.
 */
import { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { api } from '../services/api';
import {
  Sparkles,
  Key,
  CheckCircle2,
  AlertCircle,
  ExternalLink,
  Cpu,
  ArrowRight,
} from 'lucide-react';

const PROVIDER_METADATA = {
  groq: {
    name: 'Groq',
    tagline: 'Ultra-fast LPU inference (Recommended)',
    keyUrl: 'https://console.groq.com/keys',
    freeTag: 'Free Tier Available',
  },
  gemini: {
    name: 'Google Gemini',
    tagline: 'Gemini 2.0 Flash conversational model',
    keyUrl: 'https://aistudio.google.com/app/apikey',
    freeTag: 'Free Tier Available',
  },
  openrouter: {
    name: 'OpenRouter',
    tagline: 'Unified multi-model API access',
    keyUrl: 'https://openrouter.ai/keys',
    freeTag: 'Free & Paid Models',
  },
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

export default function OnboardingPage() {
  const [providersData, setProvidersData] = useState([]);
  const [selectedProvider, setSelectedProvider] = useState('groq');
  const [apiKey, setApiKey] = useState('');
  const [testedModel, setTestedModel] = useState('');

  const [isTesting, setIsTesting] = useState(false);
  const [testingStatus, setTestingStatus] = useState('');
  const [testResult, setTestResult] = useState(null); // { success, message, status }
  const [isSaving, setIsSaving] = useState(false);
  const [error, setError] = useState('');

  const { refreshUser } = useAuth();
  const navigate = useNavigate();

  // Load available provider options
  useEffect(() => {
    async function fetchProviders() {
      try {
        const data = await api.getProviders();
        const list = Array.isArray(data) ? data : data.providers || [];
        setProvidersData(list);
      } catch (err) {
        console.error('Failed to load providers:', err);
      }
    }
    fetchProviders();
  }, []);

  // Reset test status when provider changes
  const handleSelectProvider = (provId) => {
    setSelectedProvider(provId);
    setTestResult(null);
    setTestedModel('');
    setError('');
  };

  const handleTestConnection = async () => {
    setError('');
    setTestResult(null);

    if (!apiKey.trim()) {
      setError('Please enter your API key first.');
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
        apiKey.trim(),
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

  const handleSaveAndContinue = async () => {
    setError('');

    if (!apiKey.trim()) {
      setError('Please provide your API key before continuing.');
      return;
    }

    try {
      setIsSaving(true);
      await api.saveAIConfig({
        provider: selectedProvider,
        api_key: apiKey.trim(),
        selected_model: testedModel || undefined,
      });

      await refreshUser();
      navigate('/dashboard');
    } catch (err) {
      setError(err.message || 'Failed to save configuration.');
    } finally {
      setIsSaving(false);
    }
  };

  return (
    <div className="onboarding-page">
      <div className="onboarding-container">
        {/* Header */}
        <div className="onboarding-header">
          <div className="onboarding-icon">
            <Sparkles size={28} />
          </div>
          <h1>Connect MIRA's Brain</h1>
          <p>
            MIRA uses online AI models for intelligence. Connect your personal API key.
            Your key is <strong>Fernet-encrypted (AES-128-CBC)</strong> on your laptop and never exposed.
          </p>
        </div>

        {error && (
          <div className="auth-error-alert">
            <AlertCircle size={18} />
            <span>{error}</span>
          </div>
        )}

        {/* Step 1: Provider Selection */}
        <div className="onboarding-step-card">
          <div className="step-badge">Step 1</div>
          <h2 className="step-title">Select your AI Provider</h2>

          <div className="provider-grid">
            {providersData.map((p) => {
              const meta = PROVIDER_METADATA[p.id] || {
                name: p.name,
                tagline: '',
                keyUrl: '',
                freeTag: '',
              };
              const isSelected = selectedProvider === p.id;

              return (
                <div
                  key={p.id}
                  className={`provider-card ${isSelected ? 'selected' : ''}`}
                  onClick={() => handleSelectProvider(p.id)}
                >
                  <div className="provider-card-header">
                    <span className="provider-name">{meta.name}</span>
                    <span className="provider-free-tag">{meta.freeTag}</span>
                  </div>
                  <p className="provider-tagline">{meta.tagline}</p>
                </div>
              );
            })}
          </div>
        </div>

        {/* Step 2: API Key Entry & Connection Test */}
        <div className="onboarding-step-card">
          <div className="step-badge">Step 2</div>
          <h2 className="step-title">Enter your {PROVIDER_METADATA[selectedProvider]?.name} API Key</h2>

          <div className="api-key-help">
            <span>Don't have an API key yet? </span>
            <a
              href={PROVIDER_METADATA[selectedProvider]?.keyUrl}
              target="_blank"
              rel="noopener noreferrer"
              className="key-link"
            >
              Get free {PROVIDER_METADATA[selectedProvider]?.name} Key
              <ExternalLink size={13} />
            </a>
          </div>

          <div className="form-group">
            <label htmlFor="apiKey">Personal API Key</label>
            <div className="key-input-wrapper">
              <Key size={18} className="key-icon" />
              <input
                id="apiKey"
                type="password"
                placeholder={`Paste your ${PROVIDER_METADATA[selectedProvider]?.name} key here...`}
                value={apiKey}
                onChange={(e) => setApiKey(e.target.value)}
              />
            </div>
          </div>

          {/* Test Connection Button & Result */}
          <div className="test-connection-section">
            <button
              type="button"
              className="btn-test-connection"
              onClick={handleTestConnection}
              disabled={isTesting || !apiKey.trim()}
            >
              <Cpu size={16} />
              <span>{isTesting ? (testingStatus || 'Testing connection...') : 'Test Connection'}</span>
            </button>

            {testResult && (
              <div
                className={`test-result-badge ${
                  testResult.success ? 'success' : 'failure'
                }`}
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

        {/* Action Controls */}
        <div className="onboarding-actions">
          <button
            type="button"
            className="btn-launch-assistant"
            onClick={handleSaveAndContinue}
            disabled={isSaving || !apiKey.trim()}
          >
            <span>{isSaving ? 'Encrypting & Saving...' : 'Save & Launch Assistant'}</span>
            <ArrowRight size={18} />
          </button>
        </div>
      </div>
    </div>
  );
}
