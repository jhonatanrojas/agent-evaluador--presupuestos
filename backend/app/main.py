"""Punto de entrada principal de la API de propuesta_servicios."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from app.config import Settings, get_settings


def health_payload() -> dict[str, Any]:
    """Genera el payload de estado de salud del servicio."""
    settings = get_settings()
    return {
        "status": "ok",
        "service": "propuesta_servicios",
        "timezone": settings.app_timezone,
        "openrouter_configured": bool(
            settings.openrouter_api_key
            and settings.openrouter_api_key != "sk-or-v1-reemplazar"
        ),
    }


def _build_default_vault(settings: Settings):
    from app.security.vault import VaultKeyError, VaultService

    try:
        return VaultService.from_settings(settings)
    except VaultKeyError:
        return VaultService(
            master_key=VaultService.generate_master_key_hex(),
            storage_dir=settings.vault_storage_dir,
        )


def _resolve_db_path(settings: Settings, db_path: Path | str | None) -> Path:
    if db_path is not None:
        return Path(db_path)
    raw_url = settings.database_url
    if ":///" in raw_url:
        return Path(raw_url.split(":///", 1)[1])
    return Path("./data/app.db")


def create_app(
    vault: Any = None,
    openrouter_client: Any = None,
    db_path: Path | str | None = None,
) -> Any:
    """Crea y configura la instancia de FastAPI con persistencia cifrada, RBAC y rutas v1."""
    from fastapi import FastAPI, Request
    from fastapi.middleware.cors import CORSMiddleware

    from app.api.routes import api_router
    from app.db.database import PlatformDatabase
    from app.security.auth_rbac import resolve_jwt_secret, seed_default_users
    from app.services.evaluation_store import EvaluationManager
    from app.services.openrouter_client import OpenRouterClient
    from app.services.rag_chat import DocumentRagChat

    settings = get_settings()
    application = FastAPI(
        title="Agente Evaluador de Propuestas de Servicios",
        version="0.3.0",
        description="Plataforma agéntica de auditoría técnica, financiera y de seguridad.",
    )
    application.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.frontend_origin],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @application.middleware("http")
    async def add_security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault(
            "Referrer-Policy", "strict-origin-when-cross-origin"
        )
        response.headers.setdefault(
            "Permissions-Policy", "camera=(), microphone=(), geolocation=()"
        )
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; frame-ancestors 'none'; base-uri 'self'",
        )
        if (
            request.url.path.startswith("/api/v1/reports")
            or request.url.path.startswith("/api/v1/audit-logs")
            or request.url.path.startswith("/api/v1/settings")
            or request.url.path.startswith("/api/v1/dashboard")
        ):
            response.headers.setdefault("Cache-Control", "no-store")
        return response

    effective_vault = vault or _build_default_vault(settings)
    resolved_db = (
        Path(db_path)
        if db_path is not None
        else (
            Path(effective_vault.storage_dir).parent / "app.db"
            if vault is not None
            else _resolve_db_path(settings, None)
        )
    )
    db = PlatformDatabase(db_path=resolved_db, vault=effective_vault)
    seed_default_users(db)

    from app.services.openrouter_settings import (
        build_openrouter_client_from_config,
        resolve_effective_openrouter_config,
    )

    effective_client = openrouter_client
    if effective_client is None:
        effective_cfg = resolve_effective_openrouter_config(db, settings)
        effective_client = build_openrouter_client_from_config(effective_cfg, settings)

    repo_root = Path(__file__).resolve().parents[2]
    auto_salida_path = (
        repo_root / "salida.json"
        if vault is None and db_path is None and (repo_root / ".git").exists()
        else None
    )

    application.state.jwt_secret = resolve_jwt_secret(settings)
    application.state.evaluation_manager = EvaluationManager(
        vault=effective_vault,
        openrouter_client=effective_client,
        db=db,
        auto_write_salida_path=auto_salida_path,
    )
    application.state.rag_chat = DocumentRagChat(openrouter_client=effective_client)

    @application.get("/api/v1/health")
    async def health() -> dict[str, Any]:
        payload = health_payload()
        live_client = application.state.evaluation_manager.openrouter_client
        payload["openrouter_configured"] = bool(
            live_client is not None and live_client.is_configured()
        )
        return payload

    application.include_router(api_router)
    return application


try:
    import fastapi as _fastapi  # noqa: F401
except ImportError:
    app = None
else:
    app = create_app()
