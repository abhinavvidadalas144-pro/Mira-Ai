"""
MIRA Backend - Base AI Provider Interface
"""
from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field


class AIResponse(BaseModel):
    """Normalized response structure returned by all AI providers."""
    text: str
    provider: str
    model: str
    usage: Optional[Dict[str, Any]] = Field(default_factory=dict)


# ============================================================================
# Exception Hierarchy
# ============================================================================

class AIProviderError(Exception):
    """Base exception for all AI provider errors."""
    def __init__(self, message: str, provider: str = "unknown", status_code: int = 500):
        super().__init__(message)
        self.message = message
        self.provider = provider
        self.status_code = status_code


class InvalidApiKeyError(AIProviderError):
    """Raised when an API key is rejected by the provider."""
    def __init__(self, message: str = "Invalid API key provided.", provider: str = "unknown"):
        super().__init__(message, provider=provider, status_code=401)


class RateLimitError(AIProviderError):
    """Raised when provider rate limits are exceeded."""
    def __init__(self, message: str = "Provider rate limit reached. Please wait a moment.", provider: str = "unknown"):
        super().__init__(message, provider=provider, status_code=429)


class QuotaExceededError(AIProviderError):
    """Raised when API credits or quota are exhausted."""
    def __init__(self, message: str = "API quota exceeded. Please check your provider account credits.", provider: str = "unknown"):
        super().__init__(message, provider=provider, status_code=402)


class ModelNotFoundError(AIProviderError):
    """Raised when the requested model is invalid or unavailable."""
    def __init__(self, message: str = "Requested model is not available.", provider: str = "unknown"):
        super().__init__(message, provider=provider, status_code=404)


class ProviderTimeoutError(AIProviderError):
    """Raised when a provider request times out."""
    def __init__(self, message: str = "Provider request timed out. Please try again.", provider: str = "unknown"):
        super().__init__(message, provider=provider, status_code=504)


class SSRFValidationError(AIProviderError):
    """Raised when a custom endpoint fails security validation."""
    def __init__(self, message: str = "Invalid or restricted endpoint URL.", provider: str = "unknown"):
        super().__init__(message, provider=provider, status_code=400)


# ============================================================================
# Abstract Base Provider
# ============================================================================

class BaseAIProvider(ABC):
    """Abstract interface that all online AI provider adapters must implement."""

    def __init__(
        self,
        api_key: str,
        model: Optional[str] = None,
        custom_endpoint: Optional[str] = None,
        timeout: float = 30.0,
    ):
        if not api_key:
            raise InvalidApiKeyError("API key cannot be empty.")
        self.api_key = api_key.strip()
        self.model = model.strip() if model else None
        self.custom_endpoint = custom_endpoint.strip() if custom_endpoint else None
        self.timeout = timeout

    @abstractmethod
    async def list_models(self) -> List[Dict[str, Any]]:
        """
        Validate API key credentials by retrieving currently available models from the provider.
        Returns list of model dicts: [{"id": "...", "name": "...", ...}]
        Raises InvalidApiKeyError on authentication failure.
        """
        pass

    @abstractmethod
    async def test_connection(self) -> Dict[str, Any]:
        """
        Verify credentials and model availability.
        Returns metadata:
          {
            "success": bool,
            "key_valid": bool,
            "provider": str,
            "model": Optional[str],
            "latency_ms": int,
            "status": str,
            "message": str,
            "available_models": List[Dict[str, Any]],
            "recommended_model": Optional[str],
          }
        """
        pass

    @abstractmethod
    async def generate_response(
        self,
        messages: List[Dict[str, str]],
        system_prompt: Optional[str] = None,
        temperature: float = 0.7,
        max_tokens: int = 512,
    ) -> AIResponse:
        """
        Generate conversational completion from a list of messages.
        Messages format: [{"role": "user"|"assistant"|"system", "content": "..."}]
        Returns normalized AIResponse.
        """
        pass
