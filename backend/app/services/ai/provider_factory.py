"""
MIRA Backend - AI Provider Factory
Instantiates the appropriate provider adapter dynamically based on configuration.
"""
from typing import Optional

from app.services.ai.base_provider import BaseAIProvider, AIProviderError
from app.services.ai.groq_provider import GroqProvider
from app.services.ai.gemini_provider import GeminiProvider
from app.services.ai.openrouter_provider import OpenRouterProvider
from app.services.ai.models_catalog import is_provider_supported


class AIProviderFactory:
    """Factory to create provider instances."""

    @staticmethod
    def get_provider(
        provider: str,
        api_key: str,
        model: Optional[str] = None,
        custom_endpoint: Optional[str] = None,
        timeout: float = 30.0,
    ) -> BaseAIProvider:
        """
        Instantiate the provider adapter for the given provider slug.
        """
        norm_provider = provider.lower().strip() if provider else ""

        if not is_provider_supported(norm_provider):
            raise AIProviderError(
                f"Unsupported AI provider: '{provider}'. Supported providers: groq, gemini, openrouter.",
                provider=norm_provider,
                status_code=400,
            )

        if norm_provider == "groq":
            return GroqProvider(
                api_key=api_key,
                model=model,
                custom_endpoint=custom_endpoint,
                timeout=timeout,
            )
        elif norm_provider == "gemini":
            return GeminiProvider(
                api_key=api_key,
                model=model,
                custom_endpoint=custom_endpoint,
                timeout=timeout,
            )
        elif norm_provider == "openrouter":
            return OpenRouterProvider(
                api_key=api_key,
                model=model,
                custom_endpoint=custom_endpoint,
                timeout=timeout,
            )
        else:
            raise AIProviderError(f"No adapter implemented for '{provider}'.", provider=norm_provider)
