/**
 * MIRA Frontend - HTTP API Client
 * Centralized fetch client handling JWT authentication and error normalizations.
 */

/**
 * Base URL resolution:
 * In production (e.g. Vercel), uses VITE_API_URL (e.g. 'https://mira-ai-xe8n.onrender.com').
 * In local development, defaults to '/api' which uses the Vite dev proxy.
 */
const getBaseUrl = () => {
  const envUrl = import.meta.env?.VITE_API_URL?.trim();
  if (!envUrl) {
    return '/api';
  }
  const cleanUrl = envUrl.replace(/\/+$/, '');
  return cleanUrl.endsWith('/api') ? cleanUrl : `${cleanUrl}/api`;
};

const BASE_URL = getBaseUrl();

/**
 * Helper to retrieve stored auth token
 */
export function getStoredToken() {
  return localStorage.getItem('mira_token');
}

/**
 * Set or clear stored auth token
 */
export function setStoredToken(token) {
  if (token) {
    localStorage.setItem('mira_token', token);
  } else {
    localStorage.removeItem('mira_token');
  }
}

/**
 * Generic JSON request wrapper
 */
async function request(endpoint, options = {}) {
  const token = getStoredToken();
  const headers = {
    'Content-Type': 'application/json',
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
    ...options.headers,
  };

  const cleanEndpoint = endpoint.startsWith('/') ? endpoint : `/${endpoint}`;
  const response = await fetch(`${BASE_URL}${cleanEndpoint}`, {
    ...options,
    headers,
  });

  if (response.status === 204) {
    return null;
  }

  const data = await response.json().catch(() => ({}));

  if (!response.ok) {
    const errorMsg = data.detail || data.message || `Request failed with status ${response.status}`;
    throw new Error(typeof errorMsg === 'string' ? errorMsg : JSON.stringify(errorMsg));
  }

  return data;
}

/**
 * Multipart file upload wrapper (no Content-Type header so browser sets boundary)
 */
async function requestMultipart(endpoint, formData) {
  const token = getStoredToken();
  const headers = token ? { Authorization: `Bearer ${token}` } : {};

  const cleanEndpoint = endpoint.startsWith('/') ? endpoint : `/${endpoint}`;
  const response = await fetch(`${BASE_URL}${cleanEndpoint}`, {
    method: 'POST',
    headers,
    body: formData,
  });

  const data = await response.json().catch(() => ({}));

  if (!response.ok) {
    const errorMsg = data.detail || data.message || `Upload failed with status ${response.status}`;
    throw new Error(typeof errorMsg === 'string' ? errorMsg : JSON.stringify(errorMsg));
  }

  return data;
}

export const api = {
  // System Health
  async getHealth() {
    return request('/health');
  },

  // Auth Endpoints
  async register(userData) {
    return request('/auth/register', {
      method: 'POST',
      body: JSON.stringify(userData),
    });
  },

  async login(usernameOrEmail, password) {
    return request('/auth/login', {
      method: 'POST',
      body: JSON.stringify({ username_or_email: usernameOrEmail, password }),
    });
  },

  async getMe() {
    return request('/auth/me');
  },

  // AI Provider Endpoints
  async getProviders() {
    return request('/ai/providers');
  },

  async getSavedAIConfigs() {
    return request('/ai/config');
  },

  async saveAIConfig(config) {
    return request('/ai/config', {
      method: 'POST',
      body: JSON.stringify(config),
    });
  },

  async deleteAIConfig(provider) {
    return request(`/ai/config/${provider}`, {
      method: 'DELETE',
    });
  },

  async testAIConnection(provider, apiKey, model, customEndpoint = null) {
    return request('/ai/test-connection', {
      method: 'POST',
      body: JSON.stringify({
        provider,
        api_key: apiKey,
        model,
        selected_model: model,
        custom_endpoint: customEndpoint,
      }),
    });
  },

  // Speech Recognition (Whisper)
  async getSpeechStatus() {
    return request('/speech/status');
  },

  async transcribeAudio(audioBlob, language = null) {
    const formData = new FormData();
    formData.append('file', audioBlob, 'audio.wav');
    if (language) formData.append('language', language);
    return requestMultipart('/speech/transcribe', formData);
  },

  // Text-to-Speech (Piper)
  async getTTSVoices() {
    return request('/tts/voices');
  },

  async synthesizeSpeechJson(text, voice = null, language = 'en', speed = 1.0) {
    return request('/tts/synthesize-json', {
      method: 'POST',
      body: JSON.stringify({ text, voice, language, speed }),
    });
  },

  // Conversations
  async listConversations(limit = 50, offset = 0) {
    return request(`/conversations?limit=${limit}&offset=${offset}`);
  },

  async createConversation(title = 'New Conversation', language = 'en') {
    return request('/conversations', {
      method: 'POST',
      body: JSON.stringify({ title, language }),
    });
  },

  async getConversation(id) {
    return request(`/conversations/${id}`);
  },

  async deleteConversation(id) {
    return request(`/conversations/${id}`, {
      method: 'DELETE',
    });
  },

  async sendVoiceTurn(audioBlob, { conversationId, language, provider, voice, speed = 1.0 }) {
    const formData = new FormData();
    formData.append('file', audioBlob, 'turn.wav');
    if (conversationId) formData.append('conversation_id', conversationId);
    if (language) formData.append('language', language);
    if (provider) formData.append('provider', provider);
    if (voice) formData.append('voice', voice);
    formData.append('speed', speed.toString());
    return requestMultipart('/conversations/voice', formData);
  },

  async sendTextTurn(conversationId, text, { language = 'en', provider = null, voice = null, speed = 1.0 } = {}) {
    return request(`/conversations/${conversationId}/messages`, {
      method: 'POST',
      body: JSON.stringify({ text, language, provider, voice, speed }),
    });
  },
};
