"""Punto de entrada principal de la API de propuesta_servicios."""

from __future__ import annotations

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


def create_app(
    vault: Any = None,
    openrouter_client: Any = None,
) -> Any:
    """Crea y configura la instancia de FastAPI con cabeceras de seguridad y rutas v1."""
    from fastapi import FastAPI, Request
    from fastapi.middleware.cors import CORSMiddleware

    from app.api.routes import api_router
    from app.services.evaluation_store import EvaluationManager
    from app.services.openrouter_client import OpenRouterClient

    settings = get_settings()
    application = FastAPI(
        title="Agente Evaluador de Propuestas de Servicios",
        version="0.2.0",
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
        return response

    effective_vault = vault or _build_default_vault(settings)
    effective_client = openrouter_client
    if effective_client is None:
        candidate = OpenRouterClient.from_settings(settings)
        effective_client = candidate if candidate.is_configured() else None

    application.state.evaluation_manager = EvaluationManager(
        vault=effective_vault,
        openrouter_client=effective_client,
    )

    @application.get("/api/v1/health")
    async def health() -> dict[str, Any]:
        return health_payload()

    application.include_router(api_router)
    return application


try:
    import fastapi as _fastapi  # noqa: F401
except ImportError:
    app = None
else:
    app = create_app()
