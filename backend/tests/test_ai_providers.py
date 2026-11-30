"""
Automated unit tests for AI Provider Architecture, Adapters, SSRF Validation, and API Endpoints
"""
import pytest
from unittest.mock import patch, MagicMock
import httpx

from app.services.ai.system_prompt import get_system_prompt, BASE_MIRA_SYSTEM_PROMPT
from app.services.ai.models_catalog import get_supported_providers, is_provider_supported
from app.services.ai.url_validator import validate_custom_endpoint, SSRFValidationError
from app.services.ai.base_provider import (
    AIProviderError,
    InvalidApiKeyError,
    RateLimitError,
    QuotaExceededError,
    ModelNotFoundError,
    ProviderTimeoutError,
)
from app.services.ai.provider_factory import AIProviderFactory
from app.services.ai.groq_provider import GroqProvider
from app.services.ai.gemini_provider import GeminiProvider
from app.services.ai.openrouter_provider import OpenRouterProvider
from app.services.ai.ai_service import AIService
from app.database.crud import UserCRUD, ApiKeyCRUD
from app.schemas.user import UserCreate
from app.auth.security import hash_password, create_access_token


# ============================================================================
# 1. System Prompt & Models Catalog Tests
# ============================================================================

def test_system_prompt_configuration():
    """Verify system prompt contains MIRA persona, concise rule, and multilingual guidelines."""
    prompt = get_system_prompt()
    assert "MIRA" in prompt
    assert "female personal AI voice assistant" in prompt
    assert "English" in prompt and "Hindi" in prompt and "Telugu" in prompt
    assert "concise" in prompt.lower()

    # Language tailored prompts
    hindi_prompt = get_system_prompt("hi")
    assert "Hindi" in hindi_prompt

    telugu_prompt = get_system_prompt("te")
    assert "Telugu" in telugu_prompt


def test_models_catalog():
    """Verify supported providers list and catalog metadata."""
    providers = get_supported_providers()
    provider_ids = [p["id"] for p in providers]
    assert "groq" in provider_ids
    assert "gemini" in provider_ids
    assert "openrouter" in provider_ids
    assert is_provider_supported("groq")
    assert is_provider_supported("gemini")
    assert is_provider_supported("openrouter")
    assert not is_provider_supported("ollama")


# ============================================================================
# 2. SSRF Protection Tests
# ============================================================================

def test_url_validator_ssrf_protection():
    """Verify SSRF validation blocks private networks, localhost, and non-HTTPS endpoints."""
    # Valid HTTPS endpoints pass
    assert validate_custom_endpoint("https://openrouter.ai/api/v1") == "https://openrouter.ai/api/v1"

    # Non-HTTPS fails
    with pytest.raises(SSRFValidationError):
        validate_custom_endpoint("http://openrouter.ai/api/v1")

    # Localhost / loopback fails
    with pytest.raises(SSRFValidationError):
        validate_custom_endpoint("https://localhost:8000/api")
    with pytest.raises(SSRFValidationError):
        validate_custom_endpoint("https://127.0.0.1:8000/api")

    # Private IP fails
    with pytest.raises(SSRFValidationError):
        validate_custom_endpoint("https://192.168.1.1/api")
    with pytest.raises(SSRFValidationError):
        validate_custom_endpoint("https://10.0.0.1/api")

    # Cloud metadata fails
    with pytest.raises(SSRFValidationError):
        validate_custom_endpoint("https://169.254.169.254/latest/meta-data")


# ============================================================================
# 3. Provider Factory Tests
# ============================================================================

def test_provider_factory():
    """Verify factory returns appropriate adapter instances."""
    groq = AIProviderFactory.get_provider("groq", "gsk_dummy_key")
    assert isinstance(groq, GroqProvider)

    gemini = AIProviderFactory.get_provider("gemini", "dummy_gemini_key")
    assert isinstance(gemini, GeminiProvider)

    openrouter = AIProviderFactory.get_provider("openrouter", "sk-or-dummy")
    assert isinstance(openrouter, OpenRouterProvider)

    with pytest.raises(AIProviderError):
        AIProviderFactory.get_provider("unknown_provider", "dummy_key")


# ============================================================================
# 4. Mocked Provider Adapter Tests
# ============================================================================

@pytest.mark.asyncio
async def test_groq_provider_success():
    """Test Groq generation with mocked successful API response."""
    provider = GroqProvider(api_key="gsk_mock_test")

    mock_resp = httpx.Response(
        status_code=200,
        json={
            "choices": [{"message": {"content": "Hello! I am MIRA on Groq."}}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 8, "total_tokens": 18},
        },
        request=httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions"),
    )

    with patch.object(httpx.AsyncClient, "post", return_value=mock_resp):
        res = await provider.generate_response(
            messages=[{"role": "user", "content": "Hello"}],
            system_prompt="Test system prompt",
        )
        assert res.text == "Hello! I am MIRA on Groq."
        assert res.provider == "groq"
        assert res.usage["total_tokens"] == 18


@pytest.mark.asyncio
async def test_groq_provider_errors():
    """Test Groq error mapping for 401, 429, unavailable models, and timeout."""
    provider = GroqProvider(api_key="gsk_mock_test")

    # 401 Unauthorized during key validation (GET /models)
    resp_401 = httpx.Response(status_code=401, json={"error": {"message": "Invalid API Key"}}, request=httpx.Request("GET", "http://test"))
    with patch.object(httpx.AsyncClient, "get", return_value=resp_401):
        with pytest.raises(InvalidApiKeyError):
            await provider.test_connection()

    # Valid key (GET /models returns models), but generation encounters 429 Rate Limit
    models_resp = httpx.Response(
        status_code=200,
        json={"data": [{"id": "llama-3.3-70b-versatile", "active": True}]},
        request=httpx.Request("GET", "http://test"),
    )
    resp_429 = httpx.Response(status_code=429, json={"error": {"message": "Rate limit reached"}}, request=httpx.Request("POST", "http://test"))
    with patch.object(httpx.AsyncClient, "get", return_value=models_resp):
        with patch.object(httpx.AsyncClient, "post", return_value=resp_429):
            with pytest.raises(RateLimitError):
                await provider.test_connection()

    # Valid key, but no models found on account (empty)
    models_empty_resp = httpx.Response(
        status_code=200,
        json={"data": []},
        request=httpx.Request("GET", "http://test"),
    )
    with patch.object(httpx.AsyncClient, "get", return_value=models_empty_resp):
        res = await provider.test_connection()
        assert res["key_valid"] is True
        assert res["success"] is False
        assert res["status"] == "no_compatible_models"

    # Valid key, auto-selects available model and tests it successfully
    models_avail_resp = httpx.Response(
        status_code=200,
        json={"data": [{"id": "qwen/qwen3.8-27b", "active": True}]},
        request=httpx.Request("GET", "http://test"),
    )
    gen_ok_resp = httpx.Response(status_code=200, json={"choices": [{"message": {"content": "pong"}}]}, request=httpx.Request("POST", "http://test"))
    with patch.object(httpx.AsyncClient, "get", return_value=models_avail_resp):
        with patch.object(httpx.AsyncClient, "post", return_value=gen_ok_resp):
            res_ok = await provider.test_connection()
            assert res_ok["success"] is True
            assert res_ok["model"] == "qwen/qwen3.8-27b"

    # Timeout during model discovery
    with patch.object(httpx.AsyncClient, "get", side_effect=httpx.TimeoutException("Timeout")):
        with pytest.raises(ProviderTimeoutError):
            await provider.test_connection()


@pytest.mark.asyncio
async def test_gemini_provider_success():
    """Test Gemini generation with mocked successful API response."""
    provider = GeminiProvider(api_key="dummy_gemini_key")

    mock_resp = httpx.Response(
        status_code=200,
        json={
            "candidates": [
                {"content": {"parts": [{"text": "Namaste! I am MIRA."}]}}
            ],
            "usageMetadata": {"promptTokenCount": 5, "candidatesTokenCount": 6, "totalTokenCount": 11},
        },
        request=httpx.Request("POST", "https://test"),
    )

    with patch.object(httpx.AsyncClient, "post", return_value=mock_resp):
        res = await provider.generate_response(
            messages=[{"role": "user", "content": "Hello"}],
            system_prompt="Test system prompt",
        )
        assert res.text == "Namaste! I am MIRA."
        assert res.provider == "gemini"
        assert res.usage["total_tokens"] == 11


@pytest.mark.asyncio
async def test_gemini_provider_errors():
    """Test Gemini error mapping for auth failure, rate limit, and auto-model selection."""
    provider = GeminiProvider(api_key="dummy_gemini_key")

    # Invalid API key (400 with API_KEY_INVALID on GET /models)
    resp_400 = httpx.Response(
        status_code=400,
        json={"error": {"message": "API key not valid. Please pass a valid API key.", "status": "INVALID_ARGUMENT"}},
        request=httpx.Request("GET", "http://test"),
    )
    with patch.object(httpx.AsyncClient, "get", return_value=resp_400):
        with pytest.raises(InvalidApiKeyError):
            await provider.test_connection()

    # Valid key (GET /models succeeds), but test generation hits 429
    models_resp = httpx.Response(
        status_code=200,
        json={"models": [{"name": "models/gemini-2.0-flash", "supportedGenerationMethods": ["generateContent"]}]},
        request=httpx.Request("GET", "http://test"),
    )
    resp_429 = httpx.Response(
        status_code=429,
        json={"error": {"message": "Resource exhausted", "status": "RESOURCE_EXHAUSTED"}},
        request=httpx.Request("POST", "http://test"),
    )
    with patch.object(httpx.AsyncClient, "get", return_value=models_resp):
        with patch.object(httpx.AsyncClient, "post", return_value=resp_429):
            with pytest.raises(RateLimitError):
                await provider.test_connection()

    # Valid key, auto-selects available model and succeeds
    models_other_resp = httpx.Response(
        status_code=200,
        json={"models": [{"name": "models/gemini-1.5-flash", "supportedGenerationMethods": ["generateContent"]}]},
        request=httpx.Request("GET", "http://test"),
    )
    gen_resp_200 = httpx.Response(
        status_code=200,
        json={"candidates": [{"content": {"parts": [{"text": "pong"}]}}]},
        request=httpx.Request("POST", "http://test"),
    )
    with patch.object(httpx.AsyncClient, "get", return_value=models_other_resp):
        with patch.object(httpx.AsyncClient, "post", return_value=gen_resp_200):
            res = await provider.test_connection()
            assert res["key_valid"] is True
            assert res["success"] is True
            assert res["model"] == "gemini-1.5-flash"


@pytest.mark.asyncio
async def test_openrouter_provider_success():
    """Test OpenRouter generation with mocked successful API response."""
    provider = OpenRouterProvider(api_key="sk-or-mock")

    mock_resp = httpx.Response(
        status_code=200,
        json={
            "choices": [{"message": {"content": "Hello from OpenRouter!"}}],
            "usage": {"prompt_tokens": 12, "completion_tokens": 5, "total_tokens": 17},
        },
        request=httpx.Request("POST", "https://openrouter.ai/api/v1/chat/completions"),
    )

    with patch.object(httpx.AsyncClient, "post", return_value=mock_resp):
        res = await provider.generate_response(
            messages=[{"role": "user", "content": "Hi"}],
        )
        assert res.text == "Hello from OpenRouter!"
        assert res.provider == "openrouter"


# ============================================================================
# 5. Central AIService Integration Tests
# ============================================================================

@pytest.mark.asyncio
async def test_ai_service_user_flow(db_session):
    """Test AIService fetching user's encrypted key and coordinating generation."""
    user = await UserCRUD.create(
        db_session,
        UserCreate(email="aiservice@example.com", username="aiservice_user", password="Password123!"),
        hash_password("Password123!"),
    )
    # Save encrypted key
    await ApiKeyCRUD.create_or_update(
        db_session,
        user_id=user.id,
        provider="groq",
        plain_key="gsk_real_format_dummy_key",
        selected_model="llama-3.3-70b-versatile",
    )
    await db_session.commit()

    mock_resp = httpx.Response(
        status_code=200,
        json={"choices": [{"message": {"content": "Response via AIService"}}]},
        request=httpx.Request("POST", "http://test"),
    )

    with patch.object(httpx.AsyncClient, "post", return_value=mock_resp):
        resp = await AIService.generate_response_for_user(
            session=db_session,
            user_id=user.id,
            messages=[{"role": "user", "content": "How are you?"}],
            language="en",
        )
        assert resp.text == "Response via AIService"
        assert resp.provider == "groq"


@pytest.mark.asyncio
async def test_ai_service_no_provider_configured(db_session):
    """Calling generate_response_for_user without configured provider raises error."""
    user = await UserCRUD.create(
        db_session,
        UserCreate(email="noprovider@example.com", username="no_provider", password="Password123!"),
        hash_password("Password123!"),
    )
    await db_session.commit()

    with pytest.raises(AIProviderError) as exc_info:
        await AIService.generate_response_for_user(
            session=db_session,
            user_id=user.id,
            messages=[{"role": "user", "content": "Hi"}],
        )
    assert "No active AI provider configured" in str(exc_info.value)


# ============================================================================
# 6. API Route Integration Tests (/api/ai/...)
# ============================================================================

@pytest.mark.asyncio
async def test_api_ai_providers_list(async_client):
    """GET /api/ai/providers returns supported catalog."""
    # Register and get auth token
    reg = await async_client.post(
        "/api/auth/register",
        json={"email": "ai_route@example.com", "username": "ai_route", "password": "Password123!"},
    )
    token = reg.json()["access_token"]

    res = await async_client.get(
        "/api/ai/providers",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200
    providers = res.json()
    assert len(providers) >= 3
    ids = [p["id"] for p in providers]
    assert "groq" in ids
    assert "gemini" in ids


@pytest.mark.asyncio
async def test_api_ai_config_crud_and_isolation(async_client):
    """
    Test saving, listing, updating, and deleting provider configurations.
    Verifies user isolation between accounts.
    """
    # User 1
    reg1 = await async_client.post(
        "/api/auth/register",
        json={"email": "u1@example.com", "username": "user_one_ai", "password": "Password123!"},
    )
    token1 = reg1.json()["access_token"]

    # User 2
    reg2 = await async_client.post(
        "/api/auth/register",
        json={"email": "u2@example.com", "username": "user_two_ai", "password": "Password123!"},
    )
    token2 = reg2.json()["access_token"]

    # 1. User 1 saves Groq key
    save_res = await async_client.post(
        "/api/ai/config",
        headers={"Authorization": f"Bearer {token1}"},
        json={
            "provider": "groq",
            "api_key": "gsk_user1_secret_api_key_12345",
            "selected_model": "llama-3.3-70b-versatile",
        },
    )
    assert save_res.status_code == 200
    config_data = save_res.json()
    assert config_data["provider"] == "groq"
    assert config_data["key_preview"].startswith("gsk_")
    assert "secret" not in config_data["key_preview"]

    # 2. User 1 lists config
    list_res1 = await async_client.get(
        "/api/ai/config",
        headers={"Authorization": f"Bearer {token1}"},
    )
    assert list_res1.status_code == 200
    assert len(list_res1.json()) == 1

    # 3. User 2 lists config -> must be empty (User Isolation!)
    list_res2 = await async_client.get(
        "/api/ai/config",
        headers={"Authorization": f"Bearer {token2}"},
    )
    assert list_res2.status_code == 200
    assert len(list_res2.json()) == 0

    # 4. User 1 updates key for Groq -> should upsert, not duplicate
    update_res = await async_client.post(
        "/api/ai/config",
        headers={"Authorization": f"Bearer {token1}"},
        json={
            "provider": "groq",
            "api_key": "gsk_user1_updated_key_99999",
            "selected_model": "llama-3.1-8b-instant",
        },
    )
    assert update_res.status_code == 200
    assert update_res.json()["selected_model"] == "llama-3.1-8b-instant"

    # Verify count is still 1
    relist_res = await async_client.get(
        "/api/ai/config",
        headers={"Authorization": f"Bearer {token1}"},
    )
    assert len(relist_res.json()) == 1

    # 5. User 1 deletes config
    del_res = await async_client.delete(
        "/api/ai/config/groq",
        headers={"Authorization": f"Bearer {token1}"},
    )
    assert del_res.status_code == 200
    assert del_res.json()["success"] is True

    # Verify now empty
    empty_res = await async_client.get(
        "/api/ai/config",
        headers={"Authorization": f"Bearer {token1}"},
    )
    assert len(empty_res.json()) == 0


@pytest.mark.asyncio
async def test_api_ai_test_connection_mocked(async_client):
    """Test POST /api/ai/test-connection with mock provider replies."""
    reg = await async_client.post(
        "/api/auth/register",
        json={"email": "conn_test@example.com", "username": "conn_user", "password": "Password123!"},
    )
    token = reg.json()["access_token"]

    mock_result = {
        "success": True,
        "provider": "groq",
        "model": "llama-3.3-70b-versatile",
        "latency_ms": 115,
        "message": "Connection to Groq established successfully.",
    }

    # 1. Successful connection test with raw key
    with patch("app.api.ai.AIService.test_credentials", return_value=mock_result):
        res = await async_client.post(
            "/api/ai/test-connection",
            headers={"Authorization": f"Bearer {token}"},
            json={"provider": "groq", "api_key": "gsk_valid_mock_key"},
        )
        assert res.status_code == 200
        data = res.json()
        assert data["success"] is True
        assert data["provider"] == "groq"
        assert data["latency_ms"] == 115

    # 2. Failed connection test (401 Unauthorized)
    with patch("app.api.ai.AIService.test_credentials", side_effect=InvalidApiKeyError("Invalid API Key", provider="groq")):
        res_fail = await async_client.post(
            "/api/ai/test-connection",
            headers={"Authorization": f"Bearer {token}"},
            json={"provider": "groq", "api_key": "gsk_invalid_mock_key"},
        )
        assert res_fail.status_code == 401

    # 3. SSRF attempt via custom_endpoint
    res_ssrf = await async_client.post(
        "/api/ai/test-connection",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "provider": "openrouter",
            "api_key": "sk-or-test",
            "custom_endpoint": "https://localhost:8000/internal",
        },
    )
    assert res_ssrf.status_code == 400
    assert "forbidden" in res_ssrf.json()["detail"].lower()

    # 4. Model unavailable returns 200 with key_valid=True and status="model_unavailable"
    mock_unavailable_result = {
        "success": False,
        "key_valid": True,
        "provider": "groq",
        "model": "nonexistent-model",
        "latency_ms": 120,
        "status": "model_unavailable",
        "message": "API key authenticated successfully, but model 'nonexistent-model' is unavailable.",
        "available_models": [{"id": "qwen/qwen3.8-27b", "name": "qwen/qwen3.8-27b"}],
        "recommended_model": "qwen/qwen3.8-27b",
    }
    with patch("app.api.ai.AIService.test_credentials", return_value=mock_unavailable_result):
        res_unavail = await async_client.post(
            "/api/ai/test-connection",
            headers={"Authorization": f"Bearer {token}"},
            json={"provider": "groq", "api_key": "gsk_valid_key", "model": "nonexistent-model"},
        )
        assert res_unavail.status_code == 200
        unavail_data = res_unavail.json()
        assert unavail_data["success"] is False
        assert unavail_data["key_valid"] is True
        assert unavail_data["status"] == "model_unavailable"
        assert len(unavail_data["available_models"]) == 1
        assert unavail_data["recommended_model"] == "qwen/qwen3.8-27b"


@pytest.mark.asyncio
async def test_groq_list_models_filtering():
    """Verify Groq list_models filters out whisper and prompt-guard models."""
    provider = GroqProvider(api_key="gsk_mock")
    mock_models = {
        "data": [
            {"id": "llama-3.3-70b-versatile", "active": True, "context_window": 128000},
            {"id": "whisper-large-v3", "active": True},
            {"id": "whisper-large-v3-turbo", "active": True},
            {"id": "llama-guard-3-8b", "active": True},
            {"id": "openai/gpt-oss-120b", "active": True, "context_window": 131072},
        ]
    }
    resp = httpx.Response(status_code=200, json=mock_models, request=httpx.Request("GET", "http://test"))
    with patch.object(httpx.AsyncClient, "get", return_value=resp):
        models = await provider.list_models()
        ids = [m["id"] for m in models]
        assert "llama-3.3-70b-versatile" in ids
        assert "openai/gpt-oss-120b" in ids
        assert "whisper-large-v3" not in ids
        assert "whisper-large-v3-turbo" not in ids
        assert "llama-guard-3-8b" not in ids


@pytest.mark.asyncio
async def test_gemini_list_models_filtering():
    """Verify Gemini list_models extracts generateContent/interactions models and strips models/ prefix."""
    provider = GeminiProvider(api_key="gemini_mock")
    mock_models = {
        "models": [
            {
                "name": "models/gemini-2.0-flash",
                "displayName": "Gemini 2.0 Flash",
                "supportedGenerationMethods": ["generateContent", "countTokens"],
                "inputTokenLimit": 1048576,
            },
            {
                "name": "models/gemini-2.5-flash",
                "displayName": "Gemini 2.5 Flash",
                "supportedGenerationMethods": ["interactions"],
                "inputTokenLimit": 1048576,
            },
            {
                "name": "models/text-embedding-004",
                "displayName": "Embedding 004",
                "supportedGenerationMethods": ["embedContent"],
            },
        ]
    }
    resp = httpx.Response(status_code=200, json=mock_models, request=httpx.Request("GET", "http://test"))
    with patch.object(httpx.AsyncClient, "get", return_value=resp):
        models = await provider.list_models()
        ids = [m["id"] for m in models]
        assert "gemini-2.0-flash" in ids
        assert "gemini-2.5-flash" in ids
        assert "text-embedding-004" not in ids
        assert all(not m["id"].startswith("models/") for m in models)
