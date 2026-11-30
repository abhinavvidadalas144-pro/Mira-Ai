"""
MIRA Backend - Groq AI Provider Adapter
Communicates with Groq's high-speed inference API (OpenAI-compatible).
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

logger = logging.getLogger("mira.ai.groq")

DEFAULT_GROQ_ENDPOINT = "https://api.groq.com/openai/v1"
DEFAULT_GROQ_MODEL = "llama-3.3-70b-versatile"

GROQ_PREFERENCE_ORDER = [
    "llama-3.3-70b-versatile",
    "llama-3.1-8b-instant",
    "openai/gpt-oss-120b",
    "openai/gpt-oss-20b",
    "qwen/qwen3.8-27b",
    "allam-2-7b",
    "llama3-70b-8192",
    "llama3-8b-8192",
    "mixtral-8x7b-32768",
    "gemma2-9b-it",
]

GROQ_NON_CHAT_KEYWORDS = [
    "whisper", "orpheus", "guard", "safeguard", "embedding", "embed", "tts", "audio"
]


class GroqProvider(BaseAIProvider):
    """Adapter for Groq LPU inference engine."""

    def __init__(
        self,
        api_key: str,
        model: Optional[str] = None,
        custom_endpoint: Optional[str] = None,
        timeout: float = 30.0,
    ):
        super().__init__(api_key, model, custom_endpoint, timeout)
        self.endpoint = (self.custom_endpoint or DEFAULT_GROQ_ENDPOINT).rstrip("/")
        self.model = self.model or DEFAULT_GROQ_MODEL

    async def list_models(self) -> List[Dict[str, Any]]:
        """
        Validate API key by retrieving active models from Groq.
        Filters for chat-completion compatible models.
        """
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                res = await client.get(
                    f"{self.endpoint}/models",
                    headers={
                        "Authorization": f"Bearer {self.api_key}",
                        "Content-Type": "application/json",
                    },
                )
                if res.status_code == 200:
                    data = res.json().get("data", [])
                    chat_models = []
                    for m in data:
                        mid = m.get("id", "")
                        lower_id = mid.lower()
                        # Filter out non-chat models (audio, whisper, guard, embeddings)
                        if (
                            m.get("active", True)
                            and not any(kw in lower_id for kw in GROQ_NON_CHAT_KEYWORDS)
                        ):
                            chat_models.append({
                                "id": mid,
                                "name": mid,
                                "context_window": m.get("context_window", 128000),
                                "is_free": True,
                            })
                    return chat_models
                self._handle_http_error(res)

        except httpx.TimeoutException as e:
            raise ProviderTimeoutError(f"Groq request timed out after {self.timeout}s.", provider="groq") from e
        except httpx.RequestError as e:
            raise AIProviderError(f"Network error connecting to Groq: {e}", provider="groq") from e

    async def test_connection(self) -> Dict[str, Any]:
        """
        Automatic model selection and verification:
        1. Validate API key and retrieve available models via GET /models.
        2. Automatically select best compatible model and test generation.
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
                "provider": "groq",
                "model": None,
                "latency_ms": latency_ms,
                "status": "no_compatible_models",
                "message": "API key authenticated, but no compatible text models were found.",
                "available_models": [],
                "recommended_model": None,
            }

        # Step 2: Build candidate list in order of preference
        candidates: List[str] = []
        if self.model and self.model in available_ids and not any(kw in self.model.lower() for kw in GROQ_NON_CHAT_KEYWORDS):
            candidates.append(self.model)

        for pm in GROQ_PREFERENCE_ORDER:
            if pm in available_ids and pm not in candidates:
                candidates.append(pm)

        for aid in available_ids:
            if aid not in candidates and not any(kw in aid.lower() for kw in GROQ_NON_CHAT_KEYWORDS):
                candidates.append(aid)

        # Try up to 8 candidates to be robust
        candidates = candidates[:8]

        # Step 3: Test lightweight generation on candidates with retry
        last_error = None
        for candidate in candidates:
            try:
                async with httpx.AsyncClient(timeout=self.timeout) as client:
                    res = await client.post(
                        f"{self.endpoint}/chat/completions",
                        headers={
                            "Authorization": f"Bearer {self.api_key}",
                            "Content-Type": "application/json",
                        },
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
                                logger.info(f"Groq connection verified with model '{candidate}'")
                                return {
                                    "success": True,
                                    "key_valid": True,
                                    "provider": "groq",
                                    "model": candidate,
                                    "latency_ms": latency_ms,
                                    "status": "ready",
                                    "message": "Connection successful.",
                                    "available_models": available_models,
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
            "provider": "groq",
            "model": None,
            "latency_ms": latency_ms,
            "status": "no_compatible_models",
            "message": "API key valid, but could not establish response generation with available Groq models.",
            "available_models": available_models,
            "recommended_model": candidates[0] if candidates else None,
        }

    async def generate_response(
        self,
        messages: List[Dict[str, str]],
        system_prompt: Optional[str] = None,
        temperature: float = 0.7,
        max_tokens: int = 512,
    ) -> AIResponse:
        """Send chat messages to Groq and return normalized response."""
        formatted_messages = []
        if system_prompt:
            formatted_messages.append({"role": "system", "content": system_prompt})
        formatted_messages.extend(messages)

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                res = await client.post(
                    f"{self.endpoint}/chat/completions",
                    headers={
                        "Authorization": f"Bearer {self.api_key}",
                        "Content-Type": "application/json",
                    },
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
                        provider="groq",
                        model=self.model,
                        usage=usage,
                    )
                self._handle_http_error(res)

        except httpx.TimeoutException as e:
            raise ProviderTimeoutError(f"Groq request timed out after {self.timeout}s.", provider="groq") from e
        except httpx.RequestError as e:
            raise AIProviderError(f"Network error communicating with Groq: {e}", provider="groq") from e

    def _handle_http_error(self, res: httpx.Response):
        """Map Groq HTTP error codes to specialized exceptions."""
        try:
            err_data = res.json().get("error", {})
            msg = err_data.get("message", res.text)
        except Exception:
            msg = res.text or f"HTTP {res.status_code}"

        if res.status_code == 401 or (res.status_code == 400 and ("INVALID_API_KEY" in msg.upper() or "INVALID API KEY" in msg.upper())):
            raise InvalidApiKeyError(f"Groq rejected API key: {msg}", provider="groq")
        elif res.status_code == 429:
            raise RateLimitError(f"Groq rate limit exceeded: {msg}", provider="groq")
        elif res.status_code == 404:
            raise ModelNotFoundError(f"Groq model '{self.model}' not found: {msg}", provider="groq")
        elif res.status_code == 400:
            raise AIProviderError(f"Groq invalid request: {msg}", provider="groq", status_code=400)
        else:
            raise AIProviderError(f"Groq API error ({res.status_code}): {msg}", provider="groq", status_code=res.status_code)
