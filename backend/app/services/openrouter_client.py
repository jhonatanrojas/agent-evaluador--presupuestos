"""Cliente asíncrono unificado para OpenRouter (chat, visión multimodal y embeddings)."""

from __future__ import annotations

import asyncio
import base64
import json
import re
import time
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

    if isinstance(parsed, list) and len(parsed) == 1 and isinstance(parsed[0], dict):
        parsed = parsed[0]
    if not isinstance(parsed, dict):
        raise OpenRouterError("Se esperaba un objeto JSON en la respuesta del modelo.")
    return parsed


parse_json_content = _parse_json_content


class OpenRouterClient:
    """Cliente HTTPX asíncrono con reintentos y semáforo para OpenRouter."""

    def __init__(
        self,
        api_key: str,
        base_url: str = "https://openrouter.ai/api/v1",
        vision_model: str = "deepseek/deepseek-v4.1-flash",
        reasoning_model: str = "deepseek/deepseek-v4.1-flash",
        embedding_model: str = "baai/bge-m3",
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
        self.embedding_model = embedding_model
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
            embedding_model=cfg.openrouter_embedding_model,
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

    async def _post_with_retry(
        self, endpoint: str, payload: dict[str, Any]
    ) -> dict[str, Any]:
        headers = self._build_headers()
        current_payload = dict(payload)
        attempt_timeout = min(float(self.timeout_seconds), 45.0)

        async with self._semaphore:
            last_error: Exception | None = None
            for attempt in range(self.max_retries):
                try:
                    async with httpx.AsyncClient(
                        timeout=attempt_timeout,
                        transport=self._transport,
                    ) as client:
                        response = await asyncio.wait_for(
                            client.post(endpoint, headers=headers, json=current_payload),
                            timeout=attempt_timeout,
                        )
                        if (
                            response.status_code == 400
                            and "response_format" in current_payload
                        ):
                            # Algunos proveedores en OpenRouter no aceptan response_format
                            current_payload.pop("response_format", None)
                            response = await asyncio.wait_for(
                                client.post(
                                    endpoint, headers=headers, json=current_payload
                                ),
                                timeout=attempt_timeout,
                            )
                        if response.status_code in _RETRYABLE_STATUS_CODES:
                            last_error = OpenRouterError(
                                f"HTTP {response.status_code} desde OpenRouter: {response.text[:200]}"
                            )
                            if attempt < self.max_retries - 1:
                                await asyncio.sleep(0.5 * (2**attempt))
                                continue
                            raise last_error
                        if response.status_code >= 400:
                            raise OpenRouterError(
                                f"Error OpenRouter HTTP {response.status_code}: {response.text[:300]}"
                            )
                        return response.json()
                except (
                    asyncio.TimeoutError,
                    httpx.TimeoutException,
                    httpx.TransportError,
                ) as exc:
                    last_error = exc
                    if attempt < self.max_retries - 1:
                        await asyncio.sleep(0.5 * (2**attempt))
                        continue
                    raise OpenRouterError(
                        f"Fallo de red hacia OpenRouter: {exc}"
                    ) from exc

            raise OpenRouterError(f"Fallo agotando reintentos: {last_error}")

    async def _post_chat_completions(self, payload: dict[str, Any]) -> dict[str, Any]:
        data = await self._post_with_retry(
            f"{self.base_url}/chat/completions", payload
        )
        choices = data.get("choices") or []
        if not choices:
            raise OpenRouterError("Respuesta de OpenRouter sin choices.")
        content = choices[0].get("message", {}).get("content", "")
        return _parse_json_content(content)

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

    async def chat_with_tools(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        tool_choice: str = "auto",
        model: str | None = None,
        temperature: float = 0.0,
    ) -> dict[str, Any]:
        """Ejecuta una llamada de chat con soporte nativo de Function/Tool Calling."""
        payload: dict[str, Any] = {
            "model": model or self.reasoning_model,
            "temperature": temperature,
            "messages": messages,
            "tools": tools,
            "tool_choice": tool_choice,
        }
        data = await self._post_with_retry(
            f"{self.base_url}/chat/completions", payload
        )
        choices = data.get("choices") or []
        if not choices:
            raise OpenRouterError("Respuesta de OpenRouter sin choices en tool calling.")
        message = choices[0].get("message")
        if not isinstance(message, dict):
            raise OpenRouterError("Mensaje inválido en respuesta tool calling de OpenRouter.")
        return message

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
                        {"type": "image_url", "image_url": {"url": data_uri, "detail": "high"}},
                    ],
                },
            ],
        }
        return await self._post_chat_completions(payload)

    async def embed_texts(
        self,
        texts: list[str],
        model: str | None = None,
    ) -> list[list[float]]:
        """Genera embeddings vectoriales vía OpenRouter (/embeddings)."""
        if not texts:
            return []
        payload: dict[str, Any] = {
            "model": model or self.embedding_model,
            "input": texts,
        }
        data = await self._post_with_retry(f"{self.base_url}/embeddings", payload)
        items = sorted(data.get("data") or [], key=lambda d: d.get("index", 0))
        vectors = [item["embedding"] for item in items if "embedding" in item]
        if len(vectors) != len(texts):
            raise OpenRouterError(
                f"Se esperaban {len(texts)} embeddings y se recibieron {len(vectors)}."
            )
        return vectors

    async def test_connection(self, model: str | None = None) -> dict[str, Any]:
        """Ejecuta una prueba ligera de conectividad y credenciales contra OpenRouter."""
        target_model = (model or self.reasoning_model).strip() or self.reasoning_model
        if not self.is_configured():
            return {
                "ok": False,
                "model": target_model,
                "latency_ms": 0,
                "message": "No hay API key de OpenRouter configurada.",
            }

        payload: dict[str, Any] = {
            "model": target_model,
            "temperature": 0.0,
            "max_tokens": 8,
            "messages": [{"role": "user", "content": "Responde OK"}],
        }
        headers = self._build_headers()
        t0 = time.perf_counter()
        try:
            async with httpx.AsyncClient(
                timeout=min(self.timeout_seconds, 15.0),
                transport=self._transport,
            ) as client:
                response = await client.post(
                    f"{self.base_url}/chat/completions",
                    headers=headers,
                    json=payload,
                )
        except Exception as exc:
            latency_ms = int(round((time.perf_counter() - t0) * 1000))
            return {
                "ok": False,
                "model": target_model,
                "latency_ms": latency_ms,
                "message": f"Error de conexión hacia OpenRouter ({type(exc).__name__}).",
            }

        latency_ms = int(round((time.perf_counter() - t0) * 1000))
        if response.status_code == 200:
            data = response.json() if response.content else {}
            if not (data.get("choices") or []):
                return {
                    "ok": False,
                    "model": target_model,
                    "latency_ms": latency_ms,
                    "message": "OpenRouter respondió HTTP 200 sin choices válidos.",
                }
            return {
                "ok": True,
                "model": target_model,
                "latency_ms": latency_ms,
                "message": f"Conexión verificada correctamente con {target_model}.",
            }

        err_msg = f"OpenRouter respondió HTTP {response.status_code}."
        try:
            err_body = response.json()
            detail = (err_body.get("error") or {}).get("message")
            if detail:
                err_msg = f"HTTP {response.status_code}: {str(detail)[:180]}"
        except Exception:
            pass
        if response.status_code in {401, 403}:
            err_msg = "API key rechazada por OpenRouter (HTTP 401/403). Verifica tu clave."
        return {
            "ok": False,
            "model": target_model,
            "latency_ms": latency_ms,
            "message": err_msg,
        }
