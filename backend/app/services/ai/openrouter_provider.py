"""
MIRA Backend - OpenRouter AI Provider Adapter
Communicates with OpenRouter's unified gateway API (OpenAI-compatible).
"""
import time
import logging
from typing import List, Dict, Any, Optional
import httpx

from app.services.ai.base_provider import (
    BaseAIProvider,
    AIResponse,
    InvalidApiKeyError,
    RateLimitError,
    QuotaExceededError,
    ModelNotFoundError,
    ProviderTimeoutError,
    AIProviderError,
)
from app.services.ai.url_validator import validate_custom_endpoint

logger = logging.getLogger("mira.ai.openrouter")

DEFAULT_OPENROUTER_ENDPOINT = "https://openrouter.ai/api/v1"
DEFAULT_OPENROUTER_MODEL = "meta-llama/llama-3.3-70b-instruct:free"

OPENROUTER_PREFERENCE_ORDER = [
    "meta-llama/llama-3.3-70b-instruct:free",
    "google/gemini-2.0-flash-exp:free",
    "mistralai/mistral-7b-instruct:free",
    "deepseek/deepseek-r1:free",
    "meta-llama/llama-3.1-8b-instruct:free",
    "google/gemini-flash-1.5:free",
    "qwen/qwen-2.5-72b-instruct:free",
]

OPENROUTER_NON_CHAT_KEYWORDS = [
    "whisper", "embedding", "embed", "tts", "audio", "image", "flux", "stable-diffusion", "dall-e", "midjourney"
]


class OpenRouterProvider(BaseAIProvider):
    """Adapter for OpenRouter universal model gateway."""

    def __init__(
        self,
        api_key: str,
        model: Optional[str] = None,
        custom_endpoint: Optional[str] = None,
        timeout: float = 30.0,
    ):
        super().__init__(api_key, model, custom_endpoint, timeout)
        if self.custom_endpoint:
            self.endpoint = validate_custom_endpoint(self.custom_endpoint)
        else:
            self.endpoint = DEFAULT_OPENROUTER_ENDPOINT
        self.model = self.model or DEFAULT_OPENROUTER_MODEL

    def _get_headers(self) -> Dict[str, str]:
        """Headers required by OpenRouter API."""
        return {
            "Authorization": f"Bearer {self.api_key}",
            "HTTP-Referer": "https://mira-voice-assistant.local",
            "X-Title": "MIRA Personal Voice Assistant",
            "Content-Type": "application/json",
        }

    async def list_models(self) -> List[Dict[str, Any]]:
        """
        Validate API key by retrieving available models from OpenRouter.
        Filters for chat-completion compatible models.
        """
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                res = await client.get(
                    f"{self.endpoint}/models",
                    headers=self._get_headers(),
                )
                if res.status_code == 200:
                    data = res.json().get("data", [])
                    models = []
                    for m in data:
                        mid = m.get("id", "")
                        lower_id = mid.lower()
                        if any(kw in lower_id for kw in OPENROUTER_NON_CHAT_KEYWORDS):
                            continue
                        models.append({
                            "id": mid,
                            "name": m.get("name") or mid,
                            "context_window": m.get("context_length", 32768),
                            "is_free": ":free" in mid,
                        })
                    return models
                self._handle_http_error(res)

        except httpx.TimeoutException as e:
            raise ProviderTimeoutError(f"OpenRouter request timed out after {self.timeout}s.", provider="openrouter") from e
        except httpx.RequestError as e:
            raise AIProviderError(f"Network error connecting to OpenRouter: {e}", provider="openrouter") from e

    async def test_connection(self) -> Dict[str, Any]:
        """
        Automatic model selection and verification:
        1. Validate API key and retrieve available models via GET /models.
        2. Automatically select best suitable model and test minimal chat completion.
        3. If candidate model fails, retry with the next compatible candidate (up to 8 candidates).
        """
        start_time = time.perf_counter()

        # Step 1: Validate API key independently
        available_models = await self.list_models()
        available_ids = [m["id"] for m in available_models]

        if not available_ids:
            latency_ms = int((time.perf_counter() - start_time) * 1000)
            return {
                "success": False,
                "key_valid": True,
                "provider": "openrouter",
                "model": None,
                "latency_ms": latency_ms,
                "status": "no_compatible_models",
                "message": "API key authenticated, but no models were found.",
                "available_models": [],
                "recommended_model": None,
            }

        # Step 2: Build candidate list in order of preference
        candidates: List[str] = []
        if self.model and self.model in available_ids and not any(kw in self.model.lower() for kw in OPENROUTER_NON_CHAT_KEYWORDS):
            candidates.append(self.model)

        for pm in OPENROUTER_PREFERENCE_ORDER:
            if pm in available_ids and pm not in candidates:
                candidates.append(pm)

        # Add other free models
        for m in available_models:
            mid = m["id"]
            if m.get("is_free") and mid not in candidates:
                candidates.append(mid)

        # Fallback to any available models
        for aid in available_ids:
            if aid not in candidates and not any(kw in aid.lower() for kw in OPENROUTER_NON_CHAT_KEYWORDS):
                candidates.append(aid)

        candidates = candidates[:8]

        # Step 3: Test lightweight generation on candidates with retry
        last_error = None
        for candidate in candidates:
            try:
                async with httpx.AsyncClient(timeout=self.timeout) as client:
                    res = await client.post(
                        f"{self.endpoint}/chat/completions",
                        headers=self._get_headers(),
                        json={
                            "model": candidate,
                            "messages": [{"role": "user", "content": "ping"}],
                            "max_tokens": 10,
                            "temperature": 0.0,
                        },
                    )
                    latency_ms = int((time.perf_counter() - start_time) * 1000)

                    if res.status_code == 200:
                        data = res.json()
                        choices = data.get("choices", [])
                        if choices:
                            content = choices[0].get("message", {}).get("content", "")
                            if content is not None:
                                self.model = candidate
                                logger.info(f"OpenRouter connection verified with model '{candidate}'")
                                return {
                                    "success": True,
                                    "key_valid": True,
                                    "provider": "openrouter",
                                    "model": candidate,
                                    "latency_ms": latency_ms,
                                    "status": "ready",
                                    "message": "Connection successful.",
                                    "available_models": available_models[:50],
                                    "recommended_model": candidate,
                                }
                    self._handle_http_error(res)

            except InvalidApiKeyError:
                raise
            except RateLimitError as rle:
                last_error = rle
                continue
            except ModelNotFoundError as mne:
                last_error = mne
                continue
            except Exception as exc:
                last_error = exc
                continue

        latency_ms = int((time.perf_counter() - start_time) * 1000)
        if isinstance(last_error, RateLimitError):
            raise last_error

        return {
            "success": False,
            "key_valid": True,
            "provider": "openrouter",
            "model": None,
            "latency_ms": latency_ms,
            "status": "no_compatible_models",
            "message": "API key valid, but could not establish response generation with available OpenRouter models.",
            "available_models": available_models[:50],
            "recommended_model": candidates[0] if candidates else None,
        }

    async def generate_response(
        self,
        messages: List[Dict[str, str]],
        system_prompt: Optional[str] = None,
        temperature: float = 0.7,
        max_tokens: int = 512,
    ) -> AIResponse:
        """Send chat messages to OpenRouter and return normalized response."""
        formatted_messages = []
        if system_prompt:
            formatted_messages.append({"role": "system", "content": system_prompt})
        formatted_messages.extend(messages)

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                res = await client.post(
                    f"{self.endpoint}/chat/completions",
                    headers=self._get_headers(),
                    json={
                        "model": self.model,
                        "messages": formatted_messages,
                        "temperature": temperature,
                        "max_tokens": max_tokens,
                    },
                )
                if res.status_code == 200:
                    data = res.json()
                    choice = data["choices"][0]
                    content = choice["message"]["content"] or ""
                    usage = data.get("usage", {})
                    return AIResponse(
                        text=content.strip(),
                        provider="openrouter",
                        model=self.model,
                        usage=usage,
                    )
                self._handle_http_error(res)

        except httpx.TimeoutException as e:
            raise ProviderTimeoutError(f"OpenRouter request timed out after {self.timeout}s.", provider="openrouter") from e
        except httpx.RequestError as e:
            raise AIProviderError(f"Network error communicating with OpenRouter: {e}", provider="openrouter") from e

    def _handle_http_error(self, res: httpx.Response):
        """Map OpenRouter HTTP error codes to specialized exceptions."""
        try:
            err_data = res.json().get("error", {})
            msg = err_data.get("message", res.text)
        except Exception:
            msg = res.text or f"HTTP {res.status_code}"

        if res.status_code == 401:
            raise InvalidApiKeyError(f"OpenRouter rejected API key: {msg}", provider="openrouter")
        elif res.status_code == 402:
            raise QuotaExceededError(f"OpenRouter credits exhausted: {msg}", provider="openrouter")
        elif res.status_code == 429:
            raise RateLimitError(f"OpenRouter rate limit reached: {msg}", provider="openrouter")
        elif res.status_code == 404:
            raise ModelNotFoundError(f"OpenRouter model '{self.model}' not found: {msg}", provider="openrouter")
        elif res.status_code == 400:
            raise AIProviderError(f"OpenRouter invalid request: {msg}", provider="openrouter", status_code=400)
        else:
            raise AIProviderError(f"OpenRouter API error ({res.status_code}): {msg}", provider="openrouter", status_code=res.status_code)
