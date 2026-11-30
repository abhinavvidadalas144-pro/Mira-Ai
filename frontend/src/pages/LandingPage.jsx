/**
 * MIRA Frontend - Modern Landing Page
 */
import { Link } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import {
  Mic,
  ArrowRight,
  Cpu,
  Radio,
  Lock,
} from 'lucide-react';

export default function LandingPage() {
  const { isAuthenticated } = useAuth();

  return (
    <div className="landing-page">
      {/* Hero Section */}
      <section className="hero-section">
        <div className="hero-container">
          <div className="hero-badge">
            <span className="badge-pulse" />
            <span>Next-Generation Multilingual AI Voice Assistant</span>
          </div>

          <h1 className="hero-title">
            Speak Naturally. <br />
            <span className="gradient-text">MIRA Listens, Understands & Replies.</span>
          </h1>

          <p className="hero-description">
            Experience fluent voice conversations in <strong>English</strong>, <strong>हिन्दी (Hindi)</strong>,
            and <strong>తెలుగు (Telugu)</strong>. Powered by Faster-Whisper speech recognition,
            Piper neural text-to-speech, and your choice of online AI models.
          </p>

          <div className="hero-actions">
            {isAuthenticated ? (
              <Link to="/dashboard" className="btn-hero-primary">
                <span>Open MIRA Assistant</span>
                <ArrowRight size={18} />
              </Link>
            ) : (
              <>
                <Link to="/signup" className="btn-hero-primary">
                  <span>Start Speaking Free</span>
                  <ArrowRight size={18} />
                </Link>
                <Link to="/login" className="btn-hero-secondary">
                  <span>Sign In to Account</span>
                </Link>
              </>
            )}
          </div>

          {/* Interactive Voice Teaser Graphic */}
          <div className="hero-visual">
            <div className="hero-orb-card">
              <div className="orb-preview-ring ring-outer" />
              <div className="orb-preview-ring ring-middle" />
              <div className="orb-preview-core">
                <Mic size={42} className="orb-core-icon" />
              </div>
              <div className="hero-orb-tags">
                <span className="orb-tag active">Natural Female Voice</span>
                <span className="orb-tag">Instant Barge-In (Interruptible)</span>
                <span className="orb-tag">Zero Cloud Speech Lag</span>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Multilingual Support Banner */}
      <section className="languages-section">
        <div className="section-container">
          <h2 className="section-title">Fluent Multilingual Intelligence</h2>
          <p className="section-subtitle">
            Speak in your preferred language or switch between them effortlessly.
          </p>

          <div className="languages-grid">
            <div className="lang-card">
              <div className="lang-header">
                <span className="lang-name">English</span>
                <span className="lang-code">en_US</span>
              </div>
              <p className="lang-sample">
                "Hello MIRA, summarize my notes and help me draft an email."
              </p>
              <span className="lang-voice-tag">Voice: Amy (Medium)</span>
            </div>

            <div className="lang-card featured">
              <div className="lang-header">
                <span className="lang-name">हिन्दी (Hindi)</span>
                <span className="lang-code">hi_IN</span>
              </div>
              <p className="lang-sample">
                "मीरा, आज का मौसम कैसा है और मुझे एक अच्छी कहानी सुनाओ।"
              </p>
              <span className="lang-voice-tag">Voice: Priyamvada (Medium)</span>
            </div>

            <div className="lang-card">
              <div className="lang-header">
                <span className="lang-name">తెలుగు (Telugu)</span>
                <span className="lang-code">te_IN</span>
              </div>
              <p className="lang-sample">
                "మీరా, నాకు ఈ రోజు చేయవలసిన పనులను గుర్తు చేయండి."
              </p>
              <span className="lang-voice-tag">Voice: Priyamvada / Indic</span>
            </div>
          </div>
        </div>
      </section>

      {/* 3 Core Architecture Pillars */}
      <section className="features-section">
        <div className="section-container">
          <h2 className="section-title">Engineered for Performance & Privacy</h2>
          <p className="section-subtitle">
            Real software architecture, zero simulated placeholders.
          </p>

          <div className="features-grid">
            <div className="feature-card">
              <div className="feature-icon-box">
                <Cpu size={24} />
              </div>
              <h3>Local Faster-Whisper STT</h3>
              <p>
                Speech-to-text runs locally on backend CPU with INT8 quantization.
                Silero VAD automatically filters background noise with zero latency.
              </p>
            </div>

            <div className="feature-card">
              <div className="feature-icon-box">
                <Radio size={24} />
              </div>
              <h3>Piper Neural Voice TTS</h3>
              <p>
                Natural, female-voiced ONNX models generate speech directly in backend
                memory. Supports real-time interruption (barge-in) at any second.
              </p>
            </div>

            <div className="feature-card">
              <div className="feature-icon-box">
                <Lock size={24} />
              </div>
              <h3>BYOK Security (Fernet Encryption)</h3>
              <p>
                Connect your personal API key for Groq, Google Gemini, or OpenRouter.
                Keys are encrypted with AES-128-CBC at rest and never logged or exposed.
              </p>
            </div>
          </div>
        </div>
      </section>

      {/* CTA Footer Section */}
      <section className="cta-section">
        <div className="cta-container">
          <h2>Ready to talk with MIRA?</h2>
          <p>Create your account in seconds and connect your favorite AI provider.</p>
          <Link to="/signup" className="btn-cta">
            <span>Create Free Account</span>
            <ArrowRight size={18} />
          </Link>
        </div>
      </section>
    </div>
  );
}
