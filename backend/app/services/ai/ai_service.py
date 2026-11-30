"""
MIRA Backend - Central AI Service
Coordinates user-specific AI provider execution, decryption, system prompts, and responses.
"""
import logging
from typing import List, Dict, Any, Optional
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.crud import ApiKeyCRUD
from app.services.ai.base_provider import (
    BaseAIProvider,
    AIResponse,
    AIProviderError,
    InvalidApiKeyError,
    ModelNotFoundError,
)
from app.services.ai.provider_factory import AIProviderFactory
from app.services.ai.system_prompt import get_system_prompt

logger = logging.getLogger("mira.ai.service")


class AIService:
    """Central service managing AI operations for authenticated users."""

    @staticmethod
    async def test_credentials(
        provider: str,
        api_key: str,
        model: Optional[str] = None,
        custom_endpoint: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Directly test an API key before saving, or test a newly entered key.
        """
        adapter = AIProviderFactory.get_provider(
            provider=provider,
            api_key=api_key,
            model=model,
            custom_endpoint=custom_endpoint,
        )
        return await adapter.test_connection()

    @staticmethod
    async def test_saved_user_provider(
        session: AsyncSession,
        user_id: str,
        provider: str,
    ) -> Dict[str, Any]:
        """
        Test an existing user's saved provider configuration from the database.
        """
        record = await ApiKeyCRUD.get_by_provider(session, user_id, provider)
        if not record or not record.is_active:
            raise InvalidApiKeyError(
                f"No active configuration found for provider '{provider}'. Please configure an API key first.",
                provider=provider,
            )

        decrypted_key = await ApiKeyCRUD.get_decrypted_key(session, user_id, provider)
        if not decrypted_key:
            raise InvalidApiKeyError(f"Could not decrypt stored key for provider '{provider}'.", provider=provider)

        return await AIService.test_credentials(
            provider=record.provider,
            api_key=decrypted_key,
            model=record.selected_model,
            custom_endpoint=record.custom_endpoint,
        )

    @staticmethod
    async def generate_response_for_user(
        session: AsyncSession,
        user_id: str,
        messages: List[Dict[str, str]],
        provider: Optional[str] = None,
        language: Optional[str] = None,
        temperature: float = 0.7,
        max_tokens: int = 512,
    ) -> AIResponse:
        """
        Generate an AI assistant response using the user's configured provider.
        If provider is not specified, selects the user's primary active configuration.
        """
        # Resolve provider configuration
        record = None
        if provider:
            record = await ApiKeyCRUD.get_by_provider(session, user_id, provider)
        else:
            all_keys = await ApiKeyCRUD.get_all_for_user(session, user_id)
            active_keys = [k for k in all_keys if k.is_active]
            if active_keys:
                record = active_keys[0]

        if not record or not record.is_active:
            raise AIProviderError(
                "No active AI provider configured. Please connect an API key in settings or onboarding.",
                provider=provider or "none",
                status_code=400,
            )

        decrypted_key = await ApiKeyCRUD.get_decrypted_key(session, user_id, record.provider)
        if not decrypted_key:
            raise InvalidApiKeyError(f"Failed to decrypt stored credentials for provider '{record.provider}'.", provider=record.provider)

        adapter = AIProviderFactory.get_provider(
            provider=record.provider,
            api_key=decrypted_key,
            model=record.selected_model,
            custom_endpoint=record.custom_endpoint,
        )

        system_prompt = get_system_prompt(language)

        logger.info(f"Generating AI response for user={user_id} via provider={record.provider} model={adapter.model}")
        try:
            return await adapter.generate_response(
                messages=messages,
                system_prompt=system_prompt,
                temperature=temperature,
                max_tokens=max_tokens,
            )
        except ModelNotFoundError as mne:
            logger.warning(f"Model '{adapter.model}' unavailable for user={user_id}. Refreshing available models: {mne}")
            # Refresh model availability and auto-select a working replacement
            test_res = await adapter.test_connection()
            new_model = test_res.get("model")
            if test_res.get("success") and new_model and new_model != record.selected_model:
                logger.info(f"Updating internal model configuration for user={user_id} provider={record.provider}: {record.selected_model} -> {new_model}")
                record.selected_model = new_model
                await session.commit()
                adapter.model = new_model
                return await adapter.generate_response(
                    messages=messages,
                    system_prompt=system_prompt,
                    temperature=temperature,
                    max_tokens=max_tokens,
                )
            raise mne
