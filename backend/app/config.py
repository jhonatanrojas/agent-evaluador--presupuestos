"""Configuración centralizada de la aplicación."""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache


@dataclass(frozen=True)
class Settings:
    """Parámetros de configuración cargados desde variables de entorno."""

    openrouter_api_key: str = ""
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    openrouter_vision_model: str = "google/gemini-2.5-flash"
    openrouter_reasoning_model: str = "google/gemini-2.5-pro"
    openrouter_site_url: str = "https://localhost:8443"
    openrouter_app_name: str = "PropuestaServiciosAuditor"
    vault_master_key: str = ""
    jwt_secret_key: str = ""
    database_url: str = "sqlite+aiosqlite:///./data/app.db"
    vault_storage_dir: str = "./storage/vault"
    bcv_rate_usd_ves: float = 0.0
    app_timezone: str = "America/Caracas"
    backend_host: str = "0.0.0.0"
    backend_port: int = 8000
    frontend_origin: str = "http://localhost:5173"

    @classmethod
    def from_env(cls) -> Settings:
        """Construye la configuración leyendo variables de entorno."""
        return cls(
            openrouter_api_key=os.getenv("OPENROUTER_API_KEY", ""),
            openrouter_base_url=os.getenv(
                "OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1"
            ),
            openrouter_vision_model=os.getenv(
                "OPENROUTER_VISION_MODEL", "google/gemini-2.5-flash"
            ),
            openrouter_reasoning_model=os.getenv(
                "OPENROUTER_REASONING_MODEL", "google/gemini-2.5-pro"
            ),
            openrouter_site_url=os.getenv(
                "OPENROUTER_SITE_URL", "https://localhost:8443"
            ),
            openrouter_app_name=os.getenv(
                "OPENROUTER_APP_NAME", "PropuestaServiciosAuditor"
            ),
            vault_master_key=os.getenv("VAULT_MASTER_KEY", ""),
            jwt_secret_key=os.getenv("JWT_SECRET_KEY", ""),
            database_url=os.getenv("DATABASE_URL", "sqlite+aiosqlite:///./data/app.db"),
            vault_storage_dir=os.getenv("VAULT_STORAGE_DIR", "./storage/vault"),
            bcv_rate_usd_ves=float(os.getenv("BCV_RATE_USD_VES", "0.0")),
            app_timezone=os.getenv("APP_TIMEZONE", "America/Caracas"),
            backend_host=os.getenv("BACKEND_HOST", "0.0.0.0"),
            backend_port=int(os.getenv("BACKEND_PORT", "8000")),
            frontend_origin=os.getenv("FRONTEND_ORIGIN", "http://localhost:5173"),
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Retorna la instancia cacheada de configuración."""
    return Settings.from_env()
