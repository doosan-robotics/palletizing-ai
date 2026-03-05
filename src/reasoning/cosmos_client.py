"""Async client for VLM inference (custom URL or local Ollama).

Reference: nvidia-doosan-umanoide/reasoning/client.py
Changes:
- Custom URL + Ollama local support (OpenAI-compatible endpoints)
- Async httpx instead of sync inference
- OpenAI-compatible chat completion format
- Thin HTTP wrapper (business logic in recommender.py)
- Auto-detects local vs cloud: no API key needed for Ollama
"""

import logging
import os

import httpx

from src.exceptions import ReasoningError
from src.reasoning.parser import parse_cosmos_json, split_reasoning

logger = logging.getLogger(__name__)

OLLAMA_BASE_URL = "http://localhost:11434/v1"
OLLAMA_MODEL = "qwen3-vl:8b"


def _resolve_config() -> tuple[str, str, str]:
    """Resolve base_url, model, and api_key from environment.

    Priority:
    1. COSMOS_BASE_URL / COSMOS_MODEL env vars (explicit override)
    2. Fallback -> Ollama local (no API key needed)
    """
    base_url = os.environ.get("COSMOS_BASE_URL", "")
    model = os.environ.get("COSMOS_MODEL", "")

    if base_url:
        return base_url, model or OLLAMA_MODEL, ""

    return OLLAMA_BASE_URL, model or OLLAMA_MODEL, ""


class CosmosClient:
    """Async client for VLM inference (custom URL or local Ollama)."""

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
        timeout: float | None = None,
    ):
        """Initialise the client.

        Args:
            api_key: API key. Falls back to env-based auto-detection.
            base_url: Base URL for the API endpoint.
            model: Model identifier to use for inference.
            timeout: HTTP request timeout in seconds.
        """
        default_url, default_model, _ = _resolve_config()
        self.api_key = api_key if api_key is not None else ""
        self.base_url = (base_url or default_url).rstrip("/")
        self.model = model or default_model
        self.is_local = "localhost" in self.base_url or "127.0.0.1" in self.base_url
        self.timeout = timeout or (180.0 if self.is_local else 60.0)

    @property
    def is_available(self) -> bool:
        """Check if the client can make requests (key or local)."""
        return bool(self.api_key) or self.is_local

    @property
    def backend_display_name(self) -> str:
        """Human-readable description of the active VLM backend.

        Inspects already-resolved config attributes — no extra API calls made.
        """
        custom_url = os.environ.get("COSMOS_BASE_URL", "")
        if custom_url:
            return f"Custom endpoint: {self.base_url}"

        return f"{self.model} (Ollama local) \u2014 Cosmos Reason2 unavailable"

    async def call(
        self,
        prompt: str,
        max_tokens: int = 4096,
        images: list[bytes] | None = None,
    ) -> str:
        """Send a prompt to Cosmos and return raw response text.

        Args:
            prompt: The user prompt text.
            max_tokens: Maximum tokens in the response.
            images: Optional list of PNG image bytes for multimodal input.

        Returns:
            Raw response text from the model.

        Raises:
            ReasoningError: If the API call fails or no key is configured.
        """
        if not self.is_available:
            raise ReasoningError(
                "No VLM endpoint available. Set COSMOS_BASE_URL for a custom endpoint, "
                "or start Ollama locally (ollama serve + ollama pull qwen3-vl:8b)."
            )

        headers: dict[str, str] = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        # Build message content: text-only or multimodal with images
        if images:
            import base64

            content: list[dict] = [{"type": "text", "text": prompt}]
            for img_bytes in images:
                b64 = base64.b64encode(img_bytes).decode("utf-8")
                content.append(
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:image/png;base64,{b64}"},
                    }
                )
            messages = [{"role": "user", "content": content}]
        else:
            messages = [{"role": "user", "content": prompt}]

        payload = {
            "model": self.model,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": 0.2,
            "top_p": 0.7,
        }

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            try:
                response = await client.post(
                    f"{self.base_url}/chat/completions",
                    headers=headers,
                    json=payload,
                )
                response.raise_for_status()
            except httpx.HTTPStatusError as e:
                raise ReasoningError(
                    f"VLM API error {e.response.status_code}: {e.response.text}"
                ) from e
            except httpx.ConnectError as e:
                if self.is_local:
                    raise ReasoningError(
                        "Cannot connect to Ollama. Start it with: ollama serve"
                    ) from e
                raise ReasoningError(f"VLM API connection failed: {e}") from e
            except httpx.RequestError as e:
                raise ReasoningError(f"VLM API request failed: {e}") from e

        data = response.json()
        choices = data.get("choices", [])
        if not choices:
            raise ReasoningError("VLM API returned empty choices")
        return choices[0].get("message", {}).get("content", "")

    async def call_and_parse(
        self,
        prompt: str,
        expected_type: str = "object",
        max_tokens: int = 4096,
        images: list[bytes] | None = None,
    ) -> tuple[str, dict | list]:
        """Call the API, split chain-of-thought, and parse JSON from the answer.

        Args:
            prompt: The user prompt text.
            expected_type: Either "object" (dict) or "array" (list).
            max_tokens: Maximum tokens in the response.

        Returns:
            ``(chain_of_thought, parsed_json)`` tuple.
        """
        raw = await self.call(prompt, max_tokens=max_tokens, images=images)
        thinking, answer = split_reasoning(raw)
        parsed = parse_cosmos_json(answer, expected_type)
        return thinking, parsed
