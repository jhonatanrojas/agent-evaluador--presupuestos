"""Pruebas iniciales de estructura base, configuración y salud."""

from __future__ import annotations

import unittest
from pathlib import Path

from app.config import get_settings
from app.main import health_payload

ROOT_DIR = Path(__file__).resolve().parent.parent


class BaseStructureAndHealthTests(unittest.TestCase):
    """Valida la estructura base del repositorio y la configuración inicial."""

    def test_expected_directories_and_files_exist(self) -> None:
        expected_paths = [
            ROOT_DIR / ".gitignore",
            ROOT_DIR / ".env.example",
            ROOT_DIR / "README.md",
            ROOT_DIR / "backend" / "pyproject.toml",
            ROOT_DIR / "backend" / "requirements.txt",
            ROOT_DIR / "backend" / "app" / "config.py",
            ROOT_DIR / "backend" / "app" / "main.py",
            ROOT_DIR / "backend" / "app" / "security" / "__init__.py",
            ROOT_DIR / "backend" / "app" / "services" / "__init__.py",
            ROOT_DIR / "backend" / "app" / "models" / "__init__.py",
            ROOT_DIR / "backend" / "app" / "api" / "__init__.py",
            ROOT_DIR / "backend" / "app" / "cli" / "__init__.py",
            ROOT_DIR / "caddy" / "Caddyfile",
            ROOT_DIR / "frontend",
            ROOT_DIR / "scripts",
        ]
        for path in expected_paths:
            self.assertTrue(path.exists(), f"Falta ruta esperada: {path}")

    def test_env_example_contains_openrouter_and_vault_keys(self) -> None:
        content = (ROOT_DIR / ".env.example").read_text(encoding="utf-8")
        for key in (
            "OPENROUTER_API_KEY=",
            "OPENROUTER_BASE_URL=",
            "OPENROUTER_VISION_MODEL=",
            "OPENROUTER_REASONING_MODEL=",
            "OPENROUTER_EMBEDDING_MODEL=",
            "VAULT_MASTER_KEY=",
            "JWT_SECRET_KEY=",
        ):
            self.assertIn(key, content)

    def test_settings_and_health_payload(self) -> None:
        settings = get_settings()
        self.assertEqual(settings.openrouter_base_url, "https://openrouter.ai/api/v1")
        self.assertEqual(settings.app_timezone, "America/Caracas")

        payload = health_payload()
        self.assertEqual(payload["status"], "ok")
        self.assertEqual(payload["service"], "propuesta_servicios")
        self.assertEqual(payload["timezone"], "America/Caracas")


if __name__ == "__main__":
    unittest.main()
