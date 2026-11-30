# MIRA — Intelligent AI Voice Assistant

MIRA is a personal AI voice assistant with a natural-sounding voice capable of natural multilingual conversation (English, Hindi, Telugu), speech-to-text with Faster-Whisper, text-to-speech with Piper TTS, and customizable online AI providers (Groq, Google Gemini, OpenRouter).

## Architecture

```
User (Browser Microphone)
       ↓ (Audio Stream via WebSocket / HTTP)
Faster-Whisper (Backend STT, CPU INT8)
       ↓ (Transcribed Text)
Online AI Provider (Groq / Gemini / OpenRouter)
       ↓ (Assistant Response Text)
Piper TTS (Backend Voice Generation)
       ↓ (WAV Audio Stream)
Browser Audio Playback
```

## Technology Stack

- **Frontend**: React + Vite, React Router, Lucide Icons, DM Sans typography
- **Backend**: Python 3.12, FastAPI, SQLAlchemy (Async), SQLite, WebSockets
- **Speech Recognition**: Faster-Whisper (`base` model, INT8 quantized CPU execution)
- **Voice Generation**: Piper TTS (natural local female voices)
- **AI Brain**: User-provided API keys (Groq, Gemini, OpenRouter) with encryption at rest

## Project Structure

```
mira/
├── backend/
│   ├── app/
│   │   ├── api/             # REST API routers
│   │   ├── auth/            # Authentication & security
│   │   ├── config/          # App settings
│   │   ├── database/        # Async SQLAlchemy session & engine
│   │   ├── models/          # ORM models (User, ApiKey, Conversation, Message)
│   │   ├── schemas/         # Pydantic schemas
│   │   ├── services/
│   │   │   ├── ai/          # AI provider interface (Groq, Gemini, OpenRouter)
│   │   │   ├── conversation/# Orchestration pipeline
│   │   │   ├── speech/      # Faster-Whisper STT service
│   │   │   └── tts/         # Piper TTS service
│   │   ├── utils/           # Encryption & helpers
│   │   ├── websocket/       # Real-time WebSocket handlers
│   │   └── main.py          # FastAPI application entry
│   ├── requirements.txt
│   └── .env.example
├── frontend/
│   ├── src/
│   │   ├── assets/
│   │   ├── components/      # UI components (Header, MicButton, Visualizer)
│   │   ├── context/         # Auth & Voice contexts
│   │   ├── hooks/           # Custom hooks (useAudioRecorder, useWebSocket)
│   │   ├── pages/           # Landing, Login, Signup, Onboarding, Dashboard, Settings
│   │   ├── services/        # API client
│   │   └── styles/          # Global design system & DM Sans font
│   ├── package.json
│   └── vite.config.js
└── storage/
    ├── whisper_models/      # Cached Whisper model weights
    └── piper_voices/        # Local Piper ONNX models & configs
```

## Getting Started

### 1. Prerequisites
- Python 3.12+
- Node.js 18+ & npm

### 2. Backend Setup
```bash
cd backend
python -m venv venv
.\venv\Scripts\activate   # On Windows
pip install -r requirements.txt
# Copy .env.example to .env and configure secrets
uvicorn app.main:app --reload --port 8000
```

### 3. Frontend Setup
```bash
cd frontend
npm install
npm run dev
```

Visit `http://localhost:5173` to access the MIRA interface.
