"""Cliente asíncrono unificado para OpenRouter (chat y visión multimodal)."""

from __future__ import annotations

import asyncio
import base64
import json
import re
from typing import Any

import httpx

from app.config import Settings, get_settings

_RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}
_PLACEHOLDER_KEY = "sk-or-v1-reemplazar"
_JSON_FENCE_RE = re.compile(r"```(?:json)?\s*(.*?)```", re.DOTALL | re.IGNORECASE)


class OpenRouterError(Exception):
    """Error al comunicarse con la API de OpenRouter."""


class OpenRouterConfigError(OpenRouterError):
    """Configuración inválida o ausente para OpenRouter."""


def _parse_json_content(raw_content: str) -> dict[str, Any]:
    """Extrae un objeto JSON desde la respuesta textual del modelo."""
    text = (raw_content or "").strip()
    if not text:
        raise OpenRouterError("OpenRouter devolvió una respuesta vacía.")

    fenced = _JSON_FENCE_RE.search(text)
    if fenced:
        text = fenced.group(1).strip()

    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}")
        if start == -1 or end == -1 or end <= start:
            raise OpenRouterError(
                f"No se pudo parsear JSON en respuesta de OpenRouter: {text[:160]}"
            )
        try:
            parsed = json.loads(text[start : end + 1])
        except json.JSONDecodeError as exc:
            raise OpenRouterError(
                f"JSON inválido recibido desde OpenRouter: {exc}"
            ) from exc

    if not isinstance(parsed, dict):
        raise OpenRouterError("Se esperaba un objeto JSON en la respuesta del modelo.")
    return parsed


class OpenRouterClient:
    """Cliente HTTPX asíncrono con reintentos y semáforo para OpenRouter."""

    def __init__(
        self,
        api_key: str,
        base_url: str = "https://openrouter.ai/api/v1",
        vision_model: str = "google/gemini-2.5-flash",
        reasoning_model: str = "google/gemini-2.5-pro",
        site_url: str = "https://localhost:8443",
        app_name: str = "PropuestaServiciosAuditor",
        timeout_seconds: float = 60.0,
        max_retries: int = 3,
        max_concurrency: int = 5,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        normalized_url = base_url.rstrip("/")
        if not normalized_url.startswith("https://"):
            raise OpenRouterConfigError(
                "OPENROUTER_BASE_URL debe usar HTTPS para cifrado en tránsito."
            )
        self.api_key = (api_key or "").strip()
        self.base_url = normalized_url
        self.vision_model = vision_model
        self.reasoning_model = reasoning_model
        self.site_url = site_url
        self.app_name = app_name
        self.timeout_seconds = timeout_seconds
        self.max_retries = max(1, max_retries)
        self._semaphore = asyncio.Semaphore(max(1, max_concurrency))
        self._transport = transport

    @classmethod
    def from_settings(
        cls,
        settings: Settings | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> OpenRouterClient:
        """Crea el cliente a partir de Settings."""
        cfg = settings or get_settings()
        return cls(
            api_key=cfg.openrouter_api_key,
            base_url=cfg.openrouter_base_url,
            vision_model=cfg.openrouter_vision_model,
            reasoning_model=cfg.openrouter_reasoning_model,
            site_url=cfg.openrouter_site_url,
            app_name=cfg.openrouter_app_name,
            timeout_seconds=cfg.openrouter_timeout_seconds,
            max_retries=cfg.openrouter_max_retries,
            transport=transport,
        )

    def is_configured(self) -> bool:
        """Indica si existe una clave de API real de OpenRouter."""
        return bool(self.api_key and self.api_key != _PLACEHOLDER_KEY)

    def _build_headers(self) -> dict[str, str]:
        if not self.is_configured():
            raise OpenRouterConfigError(
                "OPENROUTER_API_KEY no configurada en el entorno."
            )
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": self.site_url,
            "X-Title": self.app_name,
        }

    async def _post_chat_completions(self, payload: dict[str, Any]) -> dict[str, Any]:
        headers = self._build_headers()
        endpoint = f"{self.base_url}/chat/completions"

        async with self._semaphore:
            async with httpx.AsyncClient(
                timeout=self.timeout_seconds,
                transport=self._transport,
            ) as client:
                last_error: Exception | None = None
                for attempt in range(self.max_retries):
                    try:
                        response = await client.post(
                            endpoint, headers=headers, json=payload
                        )
                        if response.status_code in _RETRYABLE_STATUS_CODES:
                            last_error = OpenRouterError(
                                f"HTTP {response.status_code} desde OpenRouter"
                            )
                            if attempt < self.max_retries - 1:
                                await asyncio.sleep(0.4 * (2**attempt))
                                continue
                            raise last_error
                        if response.status_code >= 400:
                            raise OpenRouterError(
                                f"Error OpenRouter HTTP {response.status_code}: {response.text[:300]}"
                            )
                        data = response.json()
                        choices = data.get("choices") or []
                        if not choices:
                            raise OpenRouterError(
                                "Respuesta de OpenRouter sin choices."
                            )
                        content = choices[0].get("message", {}).get("content", "")
                        return _parse_json_content(content)
                    except (httpx.TimeoutException, httpx.TransportError) as exc:
                        last_error = exc
                        if attempt < self.max_retries - 1:
                            await asyncio.sleep(0.4 * (2**attempt))
                            continue
                        raise OpenRouterError(
                            f"Fallo de red hacia OpenRouter: {exc}"
                        ) from exc

                raise OpenRouterError(f"Fallo agotando reintentos: {last_error}")

    async def chat_json(
        self,
        system_prompt: str,
        user_prompt: str,
        model: str | None = None,
        temperature: float = 0.0,
    ) -> dict[str, Any]:
        """Ejecuta una llamada de texto estructurada en JSON vía OpenRouter."""
        payload: dict[str, Any] = {
            "model": model or self.reasoning_model,
            "temperature": temperature,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        return await self._post_chat_completions(payload)

    async def extract_vision_json(
        self,
        image_bytes: bytes,
        mime_type: str,
        system_prompt: str,
        user_prompt: str,
        model: str | None = None,
    ) -> dict[str, Any]:
        """Envía una imagen en base64 al modelo multimodal de OpenRouter."""
        b64_image = base64.b64encode(image_bytes).decode("ascii")
        data_uri = f"data:{mime_type};base64,{b64_image}"
        payload: dict[str, Any] = {
            "model": model or self.vision_model,
            "temperature": 0.0,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_prompt},
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": user_prompt},
                        {"type": "image_url", "image_url": {"url": data_uri}},
                    ],
                },
            ],
        }
        return await self._post_chat_completions(payload)
