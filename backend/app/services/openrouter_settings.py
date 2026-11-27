"""Resolución de configuración efectiva de OpenRouter (.env + override cifrado en BD)."""

from __future__ import annotations

from typing import Any

import httpx

from app.config import Settings, get_settings
from app.db.database import PlatformDatabase
from app.services.openrouter_client import OpenRouterClient

_PLACEHOLDER_KEY = "sk-or-v1-reemplazar"
_MASK_VALUE = "••••••••••••••••"
OPENROUTER_SETTING_KEY = "openrouter"


def _is_valid_api_key(key: str | None) -> bool:
    cleaned = (key or "").strip()
    return bool(cleaned and cleaned != _PLACEHOLDER_KEY)


def resolve_effective_openrouter_config(
    db: PlatformDatabase,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Combina los valores por defecto del .env con los overrides cifrados guardados en BD."""
    cfg = settings or get_settings()
    stored = db.get_encrypted_setting(OPENROUTER_SETTING_KEY) or {}

    custom_key = str(stored.get("api_key") or "").strip()
    env_key = str(cfg.openrouter_api_key or "").strip()

    if _is_valid_api_key(custom_key):
        effective_key = custom_key
        api_key_source = "custom"
    elif _is_valid_api_key(env_key):
        effective_key = env_key
        api_key_source = "env"
    else:
        effective_key = ""
        api_key_source = "none"

    vision_model = str(stored.get("vision_model") or "").strip() or cfg.openrouter_vision_model
    reasoning_model = (
        str(stored.get("reasoning_model") or "").strip() or cfg.openrouter_reasoning_model
    )
    embedding_model = (
        str(stored.get("embedding_model") or "").strip() or cfg.openrouter_embedding_model
    )
    base_url = (
        str(stored.get("base_url") or "").strip() or cfg.openrouter_base_url
    ).rstrip("/")

    has_custom_override = any(
        bool(str(stored.get(k) or "").strip())
        for k in ("api_key", "vision_model", "reasoning_model", "embedding_model", "base_url")
    )

    return {
        "api_key": effective_key,
        "has_custom_api_key": _is_valid_api_key(custom_key),
        "api_key_source": api_key_source,
        "vision_model": vision_model,
        "reasoning_model": reasoning_model,
        "embedding_model": embedding_model,
        "base_url": base_url,
        "has_custom_override": has_custom_override,
        "updated_by": str(stored.get("_updated_by") or ""),
        "updated_at": str(stored.get("_updated_at") or ""),
    }


def build_public_openrouter_config(
    db: PlatformDatabase,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Construye la vista pública sin exponer jamás la API key en texto plano."""
    cfg = settings or get_settings()
    eff = resolve_effective_openrouter_config(db, cfg)
    configured = _is_valid_api_key(eff["api_key"])
    return {
        "configured": configured,
        "api_key_source": eff["api_key_source"],
        "api_key_masked": _MASK_VALUE if configured else "",
        "vision_model": eff["vision_model"],
        "reasoning_model": eff["reasoning_model"],
        "embedding_model": eff["embedding_model"],
        "base_url": eff["base_url"],
        "has_custom_override": eff["has_custom_override"],
        "updated_by": eff["updated_by"],
        "updated_at": eff["updated_at"],
        "env_defaults": {
            "has_env_api_key": _is_valid_api_key(cfg.openrouter_api_key),
            "vision_model": cfg.openrouter_vision_model,
            "reasoning_model": cfg.openrouter_reasoning_model,
            "embedding_model": cfg.openrouter_embedding_model,
            "base_url": cfg.openrouter_base_url,
        },
    }


def build_openrouter_client_from_config(
    effective: dict[str, Any],
    settings: Settings | None = None,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
) -> OpenRouterClient | None:
    """Instancia OpenRouterClient con la configuración efectiva (None si no hay API key válida)."""
    cfg = settings or get_settings()
    api_key = str(effective.get("api_key") or "").strip()
    if not _is_valid_api_key(api_key):
        return None
    return OpenRouterClient(
        api_key=api_key,
        base_url=str(effective.get("base_url") or cfg.openrouter_base_url),
        vision_model=str(effective.get("vision_model") or cfg.openrouter_vision_model),
        reasoning_model=str(
            effective.get("reasoning_model") or cfg.openrouter_reasoning_model
        ),
        embedding_model=str(
            effective.get("embedding_model") or cfg.openrouter_embedding_model
        ),
        site_url=cfg.openrouter_site_url,
        app_name=cfg.openrouter_app_name,
        timeout_seconds=cfg.openrouter_timeout_seconds,
        max_retries=cfg.openrouter_max_retries,
        transport=transport,
    )


def apply_openrouter_config_to_app(
    app: Any,
    db: PlatformDatabase,
    settings: Settings | None = None,
) -> OpenRouterClient | None:
    """Aplica en caliente la configuración efectiva sobre el gestor, ingestor y RAG."""
    cfg = settings or get_settings()
    effective = resolve_effective_openrouter_config(db, cfg)
    client = build_openrouter_client_from_config(effective, cfg)

    mgr = getattr(app.state, "evaluation_manager", None)
    if mgr is not None:
        mgr.openrouter_client = client
        if getattr(mgr, "ingestor", None) is not None:
            mgr.ingestor.openrouter_client = client

    rag = getattr(app.state, "rag_chat", None)
    if rag is not None:
        rag.openrouter_client = client

    return client
