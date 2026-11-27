"""Configuración centralizada de la aplicación."""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover - fallback antes de instalar deps
    load_dotenv = None


def _load_env_file() -> None:
    """Carga variables desde .env en la raíz si existe, sin sobrescribir el entorno."""
    if load_dotenv is None:
        return
    root_env = Path(__file__).resolve().parents[2] / ".env"
    if root_env.is_file():
        load_dotenv(dotenv_path=root_env, override=False)
    else:
        load_dotenv(override=False)


@dataclass(frozen=True)
class Settings:
    """Parámetros de configuración cargados desde variables de entorno."""

    openrouter_api_key: str = ""
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    openrouter_vision_model: str = "deepseek/deepseek-v4.1-flash"
    openrouter_reasoning_model: str = "deepseek/deepseek-v4.1-flash"
    openrouter_embedding_model: str = "baai/bge-m3"
    openrouter_web_search_model: str = "perplexity/sonar"
    openrouter_site_url: str = "https://localhost:8443"
    openrouter_app_name: str = "PropuestaServiciosAuditor"
    openrouter_timeout_seconds: float = 60.0
    openrouter_max_retries: int = 3
    vault_master_key: str = ""
    jwt_secret_key: str = ""
    database_url: str = "sqlite+aiosqlite:///./data/app.db"
    vault_storage_dir: str = "./storage/vault"
    bcv_rate_usd_ves: float = 0.0
    app_timezone: str = "America/Caracas"
    backend_host: str = "0.0.0.0"
    backend_port: int = 8000
    frontend_origin: str = "http://localhost:5173"
    max_upload_size_mb: int = 25
    max_context_pdf_size_mb: int = 5
    max_context_llm_chars: int = 12000

    @classmethod
    def from_env(cls) -> Settings:
        """Construye la configuración leyendo variables de entorno y .env."""
        _load_env_file()
        vault_key = os.getenv("VAULT_MASTER_KEY") or os.getenv("AES_MASTER_KEY", "")
        return cls(
            openrouter_api_key=os.getenv("OPENROUTER_API_KEY", ""),
            openrouter_base_url=os.getenv(
                "OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1"
            ),
            openrouter_vision_model=os.getenv(
                "OPENROUTER_VISION_MODEL", "deepseek/deepseek-v4.1-flash"
            ),
            openrouter_reasoning_model=os.getenv(
                "OPENROUTER_REASONING_MODEL", "deepseek/deepseek-v4.1-flash"
            ),
            openrouter_embedding_model=os.getenv(
                "OPENROUTER_EMBEDDING_MODEL", "baai/bge-m3"
            ),
            openrouter_web_search_model=os.getenv(
                "OPENROUTER_WEB_SEARCH_MODEL", "perplexity/sonar"
            ),
            openrouter_site_url=os.getenv(
                "OPENROUTER_SITE_URL", "https://localhost:8443"
            ),
            openrouter_app_name=os.getenv(
                "OPENROUTER_APP_NAME", "PropuestaServiciosAuditor"
            ),
            openrouter_timeout_seconds=float(
                os.getenv("OPENROUTER_TIMEOUT_SECONDS", "60.0")
            ),
            openrouter_max_retries=int(os.getenv("OPENROUTER_MAX_RETRIES", "3")),
            vault_master_key=vault_key,
            jwt_secret_key=os.getenv("JWT_SECRET_KEY", ""),
            database_url=os.getenv("DATABASE_URL", "sqlite+aiosqlite:///./data/app.db"),
            vault_storage_dir=os.getenv("VAULT_STORAGE_DIR", "./storage/vault"),
            bcv_rate_usd_ves=float(os.getenv("BCV_RATE_USD_VES", "0.0")),
            app_timezone=os.getenv("APP_TIMEZONE", "America/Caracas"),
            backend_host=os.getenv("BACKEND_HOST", "0.0.0.0"),
            backend_port=int(os.getenv("BACKEND_PORT", "8000")),
            frontend_origin=os.getenv("FRONTEND_ORIGIN", "http://localhost:5173"),
            max_upload_size_mb=int(os.getenv("MAX_UPLOAD_SIZE_MB", "25")),
            max_context_pdf_size_mb=int(os.getenv("MAX_CONTEXT_PDF_SIZE_MB", "5")),
            max_context_llm_chars=int(os.getenv("MAX_CONTEXT_LLM_CHARS", "12000")),
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Retorna la instancia cacheada de configuración."""
    return Settings.from_env()
