"""
MIRA Backend - Google Gemini AI Provider Adapter
Communicates with Google Generative AI REST API v1beta (Interactions API with generateContent fallback).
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

logger = logging.getLogger("mira.ai.gemini")

DEFAULT_GEMINI_ENDPOINT = "https://generativelanguage.googleapis.com/v1beta"
DEFAULT_GEMINI_MODEL = "gemini-flash-lite-latest"

GEMINI_PREFERENCE_ORDER = [
    "gemini-flash-lite-latest",
    "gemini-3-flash-preview",
    "gemini-3.1-flash-lite",
    "gemini-3.5-flash-lite",
    "gemini-flash-latest",
    "gemini-3.8-flash",
    "gemini-3.7-flash",
    "gemini-3.5-flash",
    "gemini-3-pro-preview",
    "gemini-2.0-flash",
    "gemini-1.5-flash",
    "gemini-2.5-flash",
]

# Non-chat / non-text keywords to filter out from model discovery
NON_TEXT_KEYWORDS = [
    "tts", "audio", "image", "video", "transcribe", "embedding",
    "embed", "lyria", "robotics", "computer-use", "safeguard", "guard"
]


class GeminiProvider(BaseAIProvider):
    """Adapter for Google Gemini REST API supporting Interactions and generateContent."""

    def __init__(
        self,
        api_key: str,
        model: Optional[str] = None,
        custom_endpoint: Optional[str] = None,
        timeout: float = 30.0,
        api_method: str = "interactions",
    ):
        super().__init__(api_key, model, custom_endpoint, timeout)
        self.endpoint = (self.custom_endpoint or DEFAULT_GEMINI_ENDPOINT).rstrip("/")
        # Clean model name (strip "models/" prefix if present)
        clean_model = self.model.replace("models/", "") if self.model else None
        self.model = clean_model or DEFAULT_GEMINI_MODEL
        self.api_method = api_method

    async def list_models(self) -> List[Dict[str, Any]]:
        """
        Validate API key by retrieving available models from Google AI Studio.
        Filters out non-text models (audio, embedding, image, tts) to isolate clean chat models.
        """
        url = f"{self.endpoint}/models?key={self.api_key}"
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                res = await client.get(
                    url,
                    headers={
                        "Content-Type": "application/json",
                        "x-goog-api-key": self.api_key,
                    },
                )
                if res.status_code == 200:
                    data = res.json().get("models", [])
                    chat_models = []
                    for m in data:
                        mid = m.get("name", "").replace("models/", "")
                        lower_id = mid.lower()
                        # Exclude audio, tts, embedding, image-only models
                        if any(kw in lower_id for kw in NON_TEXT_KEYWORDS):
                            continue
                        methods = m.get("supportedGenerationMethods", [])
                        # Accept models supporting generateContent, interactions, or unspecified
                        if methods and "generateContent" not in methods and "interactions" not in methods:
                            continue

                        display_name = m.get("displayName") or mid
                        chat_models.append({
                            "id": mid,
                            "name": display_name,
                            "description": m.get("description", ""),
                            "context_window": m.get("inputTokenLimit", 1048576),
                            "supported_methods": methods,
                            "is_free": True,
                        })
                    return chat_models
                self._handle_http_error(res)

        except httpx.TimeoutException as e:
            raise ProviderTimeoutError(f"Gemini request timed out after {self.timeout}s.", provider="gemini") from e
        except httpx.RequestError as e:
            raise AIProviderError(f"Network error connecting to Gemini: {e}", provider="gemini") from e

    async def test_connection(self) -> Dict[str, Any]:
        """
        Automatic model selection and verification:
        1. Validate API key and retrieve available models via GET /models.
        2. Identify and rank compatible text generation models.
        3. Attempt small generation test preferring Interactions API with generateContent fallback.
        4. If a candidate fails, retry with the next candidate (up to 8 candidates).
        5. Verify actual non-empty generated text before declaring success.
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
                "provider": "gemini",
                "model": None,
                "latency_ms": latency_ms,
                "status": "no_compatible_models",
                "message": "API key authenticated, but no compatible Gemini chat models were found.",
                "available_models": [],
                "recommended_model": None,
            }

        # Step 2: Build candidate list in order of preference
        candidates: List[str] = []
        if self.model and self.model in available_ids and not any(kw in self.model.lower() for kw in NON_TEXT_KEYWORDS):
            candidates.append(self.model)

        for pm in GEMINI_PREFERENCE_ORDER:
            if pm in available_ids and pm not in candidates:
                candidates.append(pm)

        for aid in available_ids:
            if aid not in candidates:
                candidates.append(aid)

        # Try up to 8 candidates to be completely resilient to demand spikes or deprecated models
        candidates = candidates[:8]

        # Step 3: Test lightweight generation on candidates with dual API support (Interactions -> generateContent)
        last_error = None
        for candidate in candidates:
            # Try 1: Google recommended Interactions API
            try:
                async with httpx.AsyncClient(timeout=self.timeout) as client:
                    i_res = await client.post(
                        f"{self.endpoint}/interactions?key={self.api_key}",
                        headers={
                            "Content-Type": "application/json",
                            "x-goog-api-key": self.api_key,
                        },
                        json={
                            "model": f"models/{candidate}",
                            "input": "ping",
                        },
                    )
                    if i_res.status_code == 200:
                        i_data = i_res.json()
                        text = self._extract_interaction_text(i_data)
                        if text:
                            latency_ms = int((time.perf_counter() - start_time) * 1000)
                            self.model = candidate
                            self.api_method = "interactions"
                            logger.info(f"Gemini connection verified using Interactions API with model '{candidate}'")
                            return {
                                "success": True,
                                "key_valid": True,
                                "provider": "gemini",
                                "model": candidate,
                                "api_method": "interactions",
                                "latency_ms": latency_ms,
                                "status": "ready",
                                "message": "Connection successful.",
                                "available_models": available_models,
                                "recommended_model": candidate,
                            }
            except (InvalidApiKeyError, RateLimitError):
                raise
            except Exception as e:
                logger.debug(f"Interactions test on {candidate} failed: {e}")

            # Try 2: generateContent fallback
            try:
                async with httpx.AsyncClient(timeout=self.timeout) as client:
                    gc_res = await client.post(
                        f"{self.endpoint}/models/{candidate}:generateContent?key={self.api_key}",
                        headers={
                            "Content-Type": "application/json",
                            "x-goog-api-key": self.api_key,
                        },
                        json={
                            "contents": [{"role": "user", "parts": [{"text": "ping"}]}],
                            "generationConfig": {"maxOutputTokens": 10, "temperature": 0.0},
                        },
                    )
                    if gc_res.status_code == 200:
                        gc_data = gc_res.json()
                        text = self._extract_generate_content_text(gc_data)
                        if text:
                            latency_ms = int((time.perf_counter() - start_time) * 1000)
                            self.model = candidate
                            self.api_method = "generateContent"
                            logger.info(f"Gemini connection verified using generateContent API with model '{candidate}'")
                            return {
                                "success": True,
                                "key_valid": True,
                                "provider": "gemini",
                                "model": candidate,
                                "api_method": "generateContent",
                                "latency_ms": latency_ms,
                                "status": "ready",
                                "message": "Connection successful.",
                                "available_models": available_models,
                                "recommended_model": candidate,
                            }
                    self._handle_http_error(gc_res)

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
            "provider": "gemini",
            "model": None,
            "latency_ms": latency_ms,
            "status": "no_compatible_models",
            "message": "API key valid, but could not establish response generation with available Gemini models.",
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
        """
        Send chat messages to Gemini and return normalized response.
        Prefers Interactions API when available, seamlessly falls back to generateContent.
        """
        clean_model = (self.model or DEFAULT_GEMINI_MODEL).replace("models/", "")

        # Attempt 1: Interactions API
        try:
            prompt_parts = []
            if system_prompt:
                prompt_parts.append(f"System: {system_prompt}")
            for msg in messages:
                role_label = "Assistant" if msg.get("role") in ("assistant", "mira", "model") else "User"
                prompt_parts.append(f"{role_label}: {msg.get('content', '')}")

            full_prompt = "\n".join(prompt_parts)

            async with httpx.AsyncClient(timeout=self.timeout) as client:
                res = await client.post(
                    f"{self.endpoint}/interactions?key={self.api_key}",
                    headers={
                        "Content-Type": "application/json",
                        "x-goog-api-key": self.api_key,
                    },
                    json={
                        "model": f"models/{clean_model}",
                        "input": full_prompt,
                    },
                )
                if res.status_code == 200:
                    data = res.json()
                    text = self._extract_interaction_text(data)
                    usage = data.get("usage", {})
                    return AIResponse(
                        text=text.strip(),
                        provider="gemini",
                        model=clean_model,
                        usage=usage,
                    )
        except Exception as e:
            logger.debug(f"Interactions API generate_response failed, falling back to generateContent: {e}")

        # Attempt 2: generateContent API
        url = f"{self.endpoint}/models/{clean_model}:generateContent?key={self.api_key}"
        contents = []
        for msg in messages:
            role = msg.get("role", "user")
            gemini_role = "model" if role in ("assistant", "mira") else "user"
            contents.append({
                "role": gemini_role,
                "parts": [{"text": msg.get("content", "")}],
            })

        body: Dict[str, Any] = {
            "contents": contents,
            "generationConfig": {
                "temperature": temperature,
                "maxOutputTokens": max_tokens,
            },
        }

        if system_prompt:
            body["systemInstruction"] = {
                "parts": [{"text": system_prompt}]
            }

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                res = await client.post(
                    url,
                    headers={
                        "Content-Type": "application/json",
                        "x-goog-api-key": self.api_key,
                    },
                    json=body,
                )
                if res.status_code == 200:
                    data = res.json()
                    text = self._extract_generate_content_text(data)
                    usage_meta = data.get("usageMetadata", {})
                    usage = {
                        "prompt_tokens": usage_meta.get("promptTokenCount", 0),
                        "completion_tokens": usage_meta.get("candidatesTokenCount", 0),
                        "total_tokens": usage_meta.get("totalTokenCount", 0),
                    }
                    return AIResponse(
                        text=text.strip(),
                        provider="gemini",
                        model=clean_model,
                        usage=usage,
                    )
                self._handle_http_error(res)

        except httpx.TimeoutException as e:
            raise ProviderTimeoutError(f"Gemini request timed out after {self.timeout}s.", provider="gemini") from e
        except httpx.RequestError as e:
            raise AIProviderError(f"Network error communicating with Gemini: {e}", provider="gemini") from e

    def _extract_interaction_text(self, data: Dict[str, Any]) -> str:
        """Extract generated model output text from Interactions API response."""
        text = ""
        for step in data.get("steps", []):
            if step.get("type") == "model_output":
                for c in step.get("content", []):
                    if c.get("type") == "text":
                        text += c.get("text", "")
        return text.strip()

    def _extract_generate_content_text(self, data: Dict[str, Any]) -> str:
        """Extract text from generateContent API response."""
        candidates = data.get("candidates", [])
        if not candidates:
            return ""
        candidate = candidates[0]
        parts = candidate.get("content", {}).get("parts", [])
        return "".join(part.get("text", "") for part in parts).strip()

    def _handle_http_error(self, res: httpx.Response):
        """
        Map Gemini HTTP error codes and JSON status to specialized exceptions.
        Strictly differentiates genuine auth errors from model modality / parameter errors.
        """
        try:
            err_data = res.json().get("error", {})
            msg = err_data.get("message", res.text)
            status_str = err_data.get("status", "")
        except Exception:
            msg = res.text or f"HTTP {res.status_code}"
            status_str = ""

        # Only raise InvalidApiKeyError on genuine authentication failure (401, 403, or API_KEY_INVALID)
        if res.status_code in (401, 403) or (
            res.status_code == 400 and ("API_KEY_INVALID" in msg.upper() or "API KEY NOT VALID" in msg.upper() or status_str in ("UNAUTHENTICATED", "PERMISSION_DENIED"))
        ):
            raise InvalidApiKeyError(f"Gemini rejected API key: {msg}", provider="gemini")
        elif res.status_code == 429 or status_str == "RESOURCE_EXHAUSTED":
            raise RateLimitError(f"Gemini rate limit or quota exceeded: {msg}", provider="gemini")
        elif res.status_code == 404:
            raise ModelNotFoundError(f"Gemini model not found or unavailable: {msg}", provider="gemini")
        elif res.status_code == 503:
            raise AIProviderError(f"Gemini service temporarily unavailable: {msg}", provider="gemini", status_code=503)
        elif res.status_code == 400:
            raise AIProviderError(f"Gemini invalid request: {msg}", provider="gemini", status_code=400)
        else:
            raise AIProviderError(f"Gemini API error ({res.status_code}): {msg}", provider="gemini", status_code=res.status_code)

