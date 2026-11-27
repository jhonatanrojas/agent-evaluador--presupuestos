"""Resolución de configuración efectiva de OpenRouter (.env + override cifrado en BD)."""

from __future__ import annotations

import re
from typing import Any

import httpx

from app.config import Settings, get_settings
from app.db.database import PlatformDatabase
from app.services.openrouter_client import OpenRouterClient

_PLACEHOLDER_KEY = "sk-or-v1-reemplazar"
_MASK_VALUE = "••••••••••••••••"
OPENROUTER_SETTING_KEY = "openrouter"

DEFAULT_MARKET_REGION_MODE = "global_default"
ALLOWED_MARKET_REGION_MODES = {"global_default", "venezuela_mix"}
VE_MARKET_PORTAL_PRESETS: tuple[str, ...] = (
    "mercadolibre.com.ve",
    "soytechno.com",
    "ivoo.com",
    "daka.com.ve",
)
MAX_CUSTOM_MARKET_DOMAINS = 10
_HOSTNAME_RE = re.compile(r"^(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,24}$")
_IPV4_RE = re.compile(r"^\d{1,3}(?:\.\d{1,3}){3}$")


def normalize_and_validate_market_domains(
    raw_domains: list[str] | None,
) -> list[str]:
    """Normaliza y valida una lista de hostnames seguros (sin esquema/rutas/IPs)."""
    if not raw_domains:
        return []
    cleaned: list[str] = []
    seen: set[str] = set()
    for raw in raw_domains:
        token = str(raw or "").strip().lower()
        if not token:
            continue
        if token.startswith("https://"):
            token = token[8:]
        elif token.startswith("http://"):
            token = token[7:]
        if token.endswith("/"):
            token = token[:-1]
        if token.startswith("www."):
            token = token[4:]
        if (
            any(ch in token for ch in ("/", "?", "#", "@", ":", " "))
            or any(ch.isspace() for ch in token)
            or _IPV4_RE.match(token)
            or token == "localhost"
            or token.endswith((".local", ".internal"))
            or not _HOSTNAME_RE.match(token)
        ):
            raise ValueError(
                f"Dominio de referencia inválido: '{raw}'. Usa solo el hostname (ej. soytechno.com)."
            )
        if token not in seen:
            seen.add(token)
            cleaned.append(token)
    if len(cleaned) > MAX_CUSTOM_MARKET_DOMAINS:
        raise ValueError(
            f"Máximo {MAX_CUSTOM_MARKET_DOMAINS} dominios personalizados permitidos."
        )
    return cleaned


def resolve_market_sources_config(stored: dict[str, Any] | None) -> dict[str, Any]:
    """Resuelve fuentes de mercado configuradas manteniendo valores por defecto neutros."""
    data = stored or {}
    raw_mode = str(data.get("market_region_mode") or DEFAULT_MARKET_REGION_MODE).strip().lower()
    mode = raw_mode if raw_mode in ALLOWED_MARKET_REGION_MODES else DEFAULT_MARKET_REGION_MODE

    include_ve = bool(data.get("include_ve_portals", False))
    raw_ve = data.get("selected_ve_portals")
    preset_set = set(VE_MARKET_PORTAL_PRESETS)
    selected_ve: list[str] = []
    if isinstance(raw_ve, list):
        for item in raw_ve:
            dom = str(item or "").strip().lower()
            if dom in preset_set and dom not in selected_ve:
                selected_ve.append(dom)

    if include_ve and not selected_ve:
        selected_ve = list(VE_MARKET_PORTAL_PRESETS)
    if mode == "venezuela_mix" and not selected_ve and not data.get("custom_market_domains"):
        include_ve = True
        selected_ve = list(VE_MARKET_PORTAL_PRESETS)

    raw_custom = data.get("custom_market_domains")
    try:
        custom_domains = (
            normalize_and_validate_market_domains(list(raw_custom))
            if isinstance(raw_custom, list)
            else []
        )
    except ValueError:
        custom_domains = []

    try:
        markup = float(data.get("import_markup_pct") or 0.0)
    except (TypeError, ValueError):
        markup = 0.0
    markup = round(max(0.0, min(100.0, markup)), 2)

    has_market_override = (
        mode != DEFAULT_MARKET_REGION_MODE
        or include_ve
        or bool(selected_ve)
        or bool(custom_domains)
        or markup > 0.0
    )

    return {
        "market_region_mode": mode,
        "include_ve_portals": include_ve,
        "selected_ve_portals": selected_ve,
        "custom_market_domains": custom_domains,
        "import_markup_pct": markup,
        "has_custom_market_override": has_market_override,
    }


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

    market_cfg = resolve_market_sources_config(stored)
    has_or_override = any(
        bool(str(stored.get(k) or "").strip())
        for k in ("api_key", "vision_model", "reasoning_model", "embedding_model", "base_url")
    )
    has_custom_override = has_or_override or market_cfg["has_custom_market_override"]

    return {
        "api_key": effective_key,
        "has_custom_api_key": _is_valid_api_key(custom_key),
        "api_key_source": api_key_source,
        "vision_model": vision_model,
        "reasoning_model": reasoning_model,
        "embedding_model": embedding_model,
        "base_url": base_url,
        "has_custom_override": has_custom_override,
        "has_custom_market_override": market_cfg["has_custom_market_override"],
        "market_region_mode": market_cfg["market_region_mode"],
        "include_ve_portals": market_cfg["include_ve_portals"],
        "selected_ve_portals": market_cfg["selected_ve_portals"],
        "custom_market_domains": market_cfg["custom_market_domains"],
        "import_markup_pct": market_cfg["import_markup_pct"],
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
        "has_custom_market_override": eff["has_custom_market_override"],
        "market_region_mode": eff["market_region_mode"],
        "include_ve_portals": eff["include_ve_portals"],
        "selected_ve_portals": eff["selected_ve_portals"],
        "custom_market_domains": eff["custom_market_domains"],
        "import_markup_pct": eff["import_markup_pct"],
        "ve_portal_presets": list(VE_MARKET_PORTAL_PRESETS),
        "updated_by": eff["updated_by"],
        "updated_at": eff["updated_at"],
        "env_defaults": {
            "has_env_api_key": _is_valid_api_key(cfg.openrouter_api_key),
            "vision_model": cfg.openrouter_vision_model,
            "reasoning_model": cfg.openrouter_reasoning_model,
            "embedding_model": cfg.openrouter_embedding_model,
            "base_url": cfg.openrouter_base_url,
            "market_region_mode": DEFAULT_MARKET_REGION_MODE,
            "include_ve_portals": False,
            "selected_ve_portals": [],
            "custom_market_domains": [],
            "import_markup_pct": 0.0,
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
