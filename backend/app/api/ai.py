"""
MIRA Backend - AI Provider Management Router
Handles provider discovery, encrypted API key configuration, and connection testing.
"""
import logging
from typing import List, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.session import get_db
from app.database.crud import ApiKeyCRUD
from app.models.user import User
from app.auth.dependencies import get_current_user
from app.schemas.api_key import (
    ApiKeyCreate,
    ApiKeyResponse,
    TestConnectionRequest,
    TestConnectionResponse,
)
from app.services.ai.models_catalog import (
    get_supported_providers,
    is_provider_supported,
    get_provider_info,
)
from app.services.ai.url_validator import validate_custom_endpoint
from app.services.ai.ai_service import AIService
from app.services.ai.base_provider import (
    AIProviderError,
    InvalidApiKeyError,
    RateLimitError,
    QuotaExceededError,
    ModelNotFoundError,
    ProviderTimeoutError,
    SSRFValidationError,
)

logger = logging.getLogger("mira.api.ai")

router = APIRouter(prefix="/ai", tags=["AI Providers"])


@router.get(
    "/providers",
    response_model=List[Dict[str, Any]],
    summary="List supported AI providers and models",
)
async def list_providers(
    current_user: User = Depends(get_current_user),
):
    """
    Return supported online AI providers with their current model catalogs,
    recommended default models, free-tier information, and documentation links.
    """
    return get_supported_providers()


@router.post(
    "/config",
    response_model=ApiKeyResponse,
    status_code=status.HTTP_200_OK,
    summary="Save or update AI provider configuration",
)
async def save_provider_config(
    payload: ApiKeyCreate,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    """
    Store or update an AI provider configuration for the authenticated user.
    The API key is strictly encrypted at rest using Fernet encryption.
    """
    provider_id = payload.provider.lower().strip()
    if not is_provider_supported(provider_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported provider '{payload.provider}'. Supported options: groq, gemini, openrouter.",
        )

    # Validate custom endpoint if provided (SSRF protection)
    cleaned_endpoint = None
    if payload.custom_endpoint:
        provider_info = get_provider_info(provider_id)
        if not provider_info or not provider_info.get("supports_custom_endpoint"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Provider '{payload.provider}' does not support custom endpoints.",
            )
        try:
            cleaned_endpoint = validate_custom_endpoint(payload.custom_endpoint)
        except SSRFValidationError as e:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=str(e),
            )

    # Auto-discover and select best model internally if omitted
    selected_model = payload.selected_model
    if not selected_model:
        try:
            test_res = await AIService.test_credentials(
                provider=provider_id,
                api_key=payload.api_key,
                custom_endpoint=cleaned_endpoint,
            )
            if test_res.get("success") and test_res.get("model"):
                selected_model = test_res["model"]
        except Exception as e:
            logger.warning(f"Could not auto-select model during save: {e}")

        if not selected_model:
            provider_info = get_provider_info(provider_id)
            if provider_info:
                selected_model = provider_info.get("default_model")

    # Upsert with encryption
    record = await ApiKeyCRUD.create_or_update(
        session=session,
        user_id=current_user.id,
        provider=provider_id,
        plain_key=payload.api_key,
        selected_model=selected_model,
        custom_endpoint=cleaned_endpoint,
    )

    logger.info(f"Updated AI config for user={current_user.id} provider={provider_id} model={selected_model}")

    return ApiKeyCRUD.to_response(record)


@router.get(
    "/config",
    response_model=List[ApiKeyResponse],
    summary="List user's configured AI providers",
)
async def get_user_configs(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    """
    Retrieve all configured providers for the current user.
    Only returns masked key previews (e.g., 'gsk_...7890'), never plaintext or ciphertext.
    """
    records = await ApiKeyCRUD.get_all_for_user(session, current_user.id)
    return [ApiKeyCRUD.to_response(rec) for rec in records]


@router.delete(
    "/config/{provider}",
    summary="Delete an AI provider configuration",
)
async def delete_provider_config(
    provider: str,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    """
    Remove the authenticated user's saved configuration for the specified provider.
    """
    provider_id = provider.lower().strip()
    deleted = await ApiKeyCRUD.delete(session, current_user.id, provider_id)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No configuration found for provider '{provider}'.",
        )
    logger.info(f"Deleted AI config for user={current_user.id} provider={provider_id}")
    return {
        "success": True,
        "message": f"Configuration for '{provider}' has been deleted.",
    }


@router.post(
    "/test-connection",
    response_model=TestConnectionResponse,
    summary="Test AI provider credentials and connectivity",
)
async def test_connection(
    payload: TestConnectionRequest,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    """
    Execute a live verification request to the selected AI provider.
    Can test newly provided credentials before saving, or test existing saved credentials.
    """
    provider_id = payload.provider.lower().strip()

    # Validate custom endpoint if provided
    cleaned_endpoint = None
    if payload.custom_endpoint:
        try:
            cleaned_endpoint = validate_custom_endpoint(payload.custom_endpoint)
        except SSRFValidationError as e:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))

    try:
        target_model = payload.selected_model or payload.model
        if payload.api_key:
            # Test unsaved credentials (e.g. during onboarding)
            result = await AIService.test_credentials(
                provider=provider_id,
                api_key=payload.api_key,
                model=target_model,
                custom_endpoint=cleaned_endpoint,
            )
        else:
            # Test saved credentials from DB
            result = await AIService.test_saved_user_provider(
                session=session,
                user_id=current_user.id,
                provider=provider_id,
            )

        return TestConnectionResponse(
            success=result.get("success", False),
            key_valid=result.get("key_valid", False),
            status=result.get("status", "ready" if result.get("success") else "unknown"),
            provider=result["provider"],
            model=result.get("model"),
            latency_ms=result.get("latency_ms", 0),
            message=result["message"],
            available_models=result.get("available_models", []),
            recommended_model=result.get("recommended_model"),
        )

    except InvalidApiKeyError as e:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(e))
    except RateLimitError as e:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(e))
    except QuotaExceededError as e:
        raise HTTPException(status_code=status.HTTP_402_PAYMENT_REQUIRED, detail=str(e))
    except ModelNotFoundError as e:
        return TestConnectionResponse(
            success=False,
            key_valid=True,
            status="model_unavailable",
            provider=provider_id,
            model=payload.selected_model or payload.model,
            latency_ms=0,
            message=str(e),
            available_models=[],
            recommended_model=None,
        )
    except ProviderTimeoutError as e:
        raise HTTPException(status_code=status.HTTP_504_GATEWAY_TIMEOUT, detail=str(e))
    except SSRFValidationError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except AIProviderError as e:
        raise HTTPException(status_code=e.status_code, detail=str(e))
    except Exception as e:
        logger.error(f"Unexpected error during connection test: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Connection test failed due to an unexpected error.")
