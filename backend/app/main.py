"""Punto de entrada principal de la API de propuesta_servicios."""

from __future__ import annotations

from typing import Any

from app.config import get_settings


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


def create_app() -> Any:
    """Crea y configura la instancia de FastAPI."""
    from fastapi import FastAPI
    from fastapi.middleware.cors import CORSMiddleware

    settings = get_settings()
    application = FastAPI(
        title="Agente Evaluador de Propuestas de Servicios",
        version="0.1.0",
        description="Plataforma agéntica de auditoría técnica y financiera.",
    )
    application.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.frontend_origin],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @application.get("/api/v1/health")
    async def health() -> dict[str, Any]:
        return health_payload()

    return application


try:
    import fastapi as _fastapi  # noqa: F401
except ImportError:
    app = None
else:
    app = create_app()
