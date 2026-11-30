"""
MIRA Backend - AI Providers & Models Catalog
Defines supported online AI providers, verified model identifiers, free tier metadata, and recommendation flags.
"""
from typing import Dict, List, Any, Optional

PROVIDERS_CATALOG: Dict[str, Dict[str, Any]] = {
    "groq": {
        "id": "groq",
        "name": "Groq",
        "description": "Ultra-fast LPU inference engine. Ideal for real-time voice conversations with minimal latency.",
        "docs_url": "https://console.groq.com/docs/models",
        "api_key_url": "https://console.groq.com/keys",
        "default_model": "llama-3.3-70b-versatile",
        "supports_custom_endpoint": False,
        "default_endpoint": "https://api.groq.com/openai/v1",
        "free_tier_info": "Generous free rate limits per minute/day (RPM/RPD) on open-access models.",
        "models": [
            {
                "id": "llama-3.3-70b-versatile",
                "name": "Llama 3.3 70B Versatile",
                "description": "State-of-the-art open model with high intelligence and high inference speed on Groq.",
                "context_window": 128000,
                "is_free": True,
                "is_recommended": True,
            },
            {
                "id": "llama-3.1-8b-instant",
                "name": "Llama 3.1 8B Instant",
                "description": "Ultra-fast response time (sub-second TTFT), great for quick voice replies.",
                "context_window": 128000,
                "is_free": True,
                "is_recommended": False,
            },
            {
                "id": "openai/gpt-oss-120b",
                "name": "GPT-OSS 120B",
                "description": "High-capacity reasoning and conversational model on Groq.",
                "context_window": 131072,
                "is_free": True,
                "is_recommended": False,
            },
            {
                "id": "openai/gpt-oss-20b",
                "name": "GPT-OSS 20B",
                "description": "Fast, high-throughput conversational model on Groq.",
                "context_window": 131072,
                "is_free": True,
                "is_recommended": False,
            },
            {
                "id": "qwen/qwen3.8-27b",
                "name": "Qwen 3.8 27B",
                "description": "Advanced multilingual open weights model.",
                "context_window": 32768,
                "is_free": True,
                "is_recommended": False,
            },
        ],
    },
    "gemini": {
        "id": "gemini",
        "name": "Google Gemini",
        "description": "Google's multimodal flagship AI. Excellent multilingual capabilities across Hindi, Telugu, and English.",
        "docs_url": "https://ai.google.dev/gemini-api/docs/models/gemini",
        "api_key_url": "https://aistudio.google.com/app/apikey",
        "default_model": "gemini-2.0-flash",
        "supports_custom_endpoint": False,
        "default_endpoint": "https://generativelanguage.googleapis.com/v1beta",
        "free_tier_info": "Free tier available via Google AI Studio with up to 15 RPM for Flash models.",
        "models": [
            {
                "id": "gemini-2.0-flash",
                "name": "Gemini 2.0 Flash",
                "description": "Next-gen multimodal model with superior speed, multimodal comprehension, and multilingual fluency.",
                "context_window": 1048576,
                "is_free": True,
                "is_recommended": True,
            },
            {
                "id": "gemini-1.5-flash",
                "name": "Gemini 1.5 Flash",
                "description": "Lightweight, cost-efficient, with 1M context window and fast responses.",
                "context_window": 1048576,
                "is_free": True,
                "is_recommended": False,
            },
            {
                "id": "gemini-2.5-flash",
                "name": "Gemini 2.5 Flash",
                "description": "Latest generation high-efficiency Gemini Flash model.",
                "context_window": 1048576,
                "is_free": True,
                "is_recommended": False,
            },
            {
                "id": "gemini-1.5-pro",
                "name": "Gemini 1.5 Pro",
                "description": "Highly capable reasoning model for complex or nuanced conversations.",
                "context_window": 2097152,
                "is_free": True,
                "is_recommended": False,
            },
        ],
    },
    "openrouter": {
        "id": "openrouter",
        "name": "OpenRouter",
        "description": "Universal unified API gateway supporting hundreds of open and proprietary AI models.",
        "docs_url": "https://openrouter.ai/docs",
        "api_key_url": "https://openrouter.ai/keys",
        "default_model": "meta-llama/llama-3.3-70b-instruct:free",
        "supports_custom_endpoint": True,
        "default_endpoint": "https://openrouter.ai/api/v1",
        "free_tier_info": "Free model variants (marked :free) available with no credit card required.",
        "models": [
            {
                "id": "meta-llama/llama-3.3-70b-instruct:free",
                "name": "Llama 3.3 70B Instruct (Free)",
                "description": "Free open-weight tier on OpenRouter with strong general knowledge.",
                "context_window": 131072,
                "is_free": True,
                "is_recommended": True,
            },
            {
                "id": "google/gemini-2.0-flash-exp:free",
                "name": "Gemini 2.0 Flash Experimental (Free)",
                "description": "Google Gemini 2.0 Flash access via OpenRouter free tier.",
                "context_window": 1048576,
                "is_free": True,
                "is_recommended": False,
            },
            {
                "id": "mistralai/mistral-7b-instruct:free",
                "name": "Mistral 7B Instruct (Free)",
                "description": "Fast and responsive open European LLM.",
                "context_window": 32768,
                "is_free": True,
                "is_recommended": False,
            },
            {
                "id": "deepseek/deepseek-r1:free",
                "name": "DeepSeek R1 (Free)",
                "description": "Open reasoning model with strong analytical capabilities.",
                "context_window": 65536,
                "is_free": True,
                "is_recommended": False,
            },
        ],
    },
}


def get_supported_providers() -> List[Dict[str, Any]]:
    """Return list of supported providers with metadata."""
    return list(PROVIDERS_CATALOG.values())


def get_provider_info(provider_id: str) -> Optional[Dict[str, Any]]:
    """Get metadata for a specific provider."""
    return PROVIDERS_CATALOG.get(provider_id.lower().strip())


def is_provider_supported(provider_id: str) -> bool:
    """Check if a provider ID is supported."""
    return provider_id.lower().strip() in PROVIDERS_CATALOG
