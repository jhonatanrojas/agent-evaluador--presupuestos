"""Pruebas de configuración segura de OpenRouter (precedencia .env/BD, cifrado, test y RBAC)."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
from fastapi.testclient import TestClient

from app.config import Settings, get_settings
from app.main import create_app
from app.security.vault import VaultService
from app.services.openrouter_client import OpenRouterClient


def _login(client: TestClient, username: str, password: str) -> dict[str, str]:
    res = client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": password},
    )
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_openrouter_settings_precedence_encryption_and_hot_reload(
    tmp_path: Path, monkeypatch
) -> None:
    env_key = "sk-or-v1-env-secret-999999"
    custom_key = "sk-or-v1-custom-secret-888888"

    monkeypatch.setenv("OPENROUTER_API_KEY", env_key)
    monkeypatch.setenv("OPENROUTER_REASONING_MODEL", "deepseek/deepseek-v4.1-flash")
    monkeypatch.setenv("OPENROUTER_VISION_MODEL", "google/gemma-4-31b-it")
    monkeypatch.setenv("OPENROUTER_EMBEDDING_MODEL", "baai/bge-m3")
    get_settings.cache_clear()

    try:
        vault = VaultService(
            master_key=VaultService.generate_master_key_hex(),
            storage_dir=tmp_path / "vault",
        )
        db_path = tmp_path / "app.db"
        app = create_app(vault=vault, db_path=db_path)
        client = TestClient(app)
        eval_headers = _login(client, "evaluador", "Evaluador2026!")

        # 1. Por defecto lee .env y jamás expone el secreto
        res_get = client.get("/api/v1/settings/openrouter", headers=eval_headers)
        assert res_get.status_code == 200, res_get.text
        data_env = res_get.json()
        assert env_key not in json.dumps(data_env)
        assert data_env["configured"] is True
        assert data_env["api_key_source"] == "env"
        assert data_env["api_key_masked"] == "••••••••••••••••"
        assert data_env["reasoning_model"] == "deepseek/deepseek-v4.1-flash"
        assert data_env["vision_model"] == "google/gemma-4-31b-it"
        assert data_env["embedding_model"] == "baai/bge-m3"
        assert data_env["has_custom_override"] is False

        # 2. Guardar override cifrado -> prevalece sobre .env y actualiza clientes en caliente
        res_put = client.put(
            "/api/v1/settings/openrouter",
            headers=eval_headers,
            json={
                "api_key": custom_key,
                "reasoning_model": "openai/gpt-4o-mini",
                "vision_model": "google/gemini-2.5-flash",
                "embedding_model": "openai/text-embedding-3-small",
            },
        )
        assert res_put.status_code == 200, res_put.text
        data_custom = res_put.json()
        assert custom_key not in json.dumps(data_custom)
        assert env_key not in json.dumps(data_custom)
        assert data_custom["api_key_source"] == "custom"
        assert data_custom["has_custom_override"] is True
        assert data_custom["reasoning_model"] == "openai/gpt-4o-mini"
        assert data_custom["vision_model"] == "google/gemini-2.5-flash"
        assert data_custom["embedding_model"] == "openai/text-embedding-3-small"

        # Verificar actualización en caliente sobre manager, ingestor y RAG
        mgr = app.state.evaluation_manager
        assert mgr.openrouter_client is not None
        assert mgr.openrouter_client.api_key == custom_key
        assert mgr.openrouter_client.reasoning_model == "openai/gpt-4o-mini"
        assert mgr.ingestor.openrouter_client.vision_model == "google/gemini-2.5-flash"
        assert app.state.rag_chat.openrouter_client.embedding_model == "openai/text-embedding-3-small"

        # Verificar que SQLite no guarda la clave en texto plano ni la bitácora la filtra
        raw_db_bytes = db_path.read_bytes()
        assert custom_key.encode("utf-8") not in raw_db_bytes
        audit_res = client.get("/api/v1/audit-logs", headers=eval_headers)
        assert custom_key not in json.dumps(audit_res.json())

        # 3. Persiste al reiniciar la app con la misma BD y bóveda
        app_restarted = create_app(vault=vault, db_path=db_path)
        assert app_restarted.state.evaluation_manager.openrouter_client.api_key == custom_key
        assert (
            app_restarted.state.evaluation_manager.openrouter_client.reasoning_model
            == "openai/gpt-4o-mini"
        )

        # 4. Restaurar valores de .env
        res_reset = client.put(
            "/api/v1/settings/openrouter",
            headers=eval_headers,
            json={"reset_to_env": True},
        )
        assert res_reset.status_code == 200
        reset_data = res_reset.json()
        assert reset_data["api_key_source"] == "env"
        assert reset_data["has_custom_override"] is False
        assert reset_data["reasoning_model"] == "deepseek/deepseek-v4.1-flash"
        assert mgr.openrouter_client.api_key == env_key
    finally:
        get_settings.cache_clear()


def test_openrouter_connection_test_and_rbac(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("OPENROUTER_API_KEY", "")
    get_settings.cache_clear()

    try:
        vault = VaultService(
            master_key=VaultService.generate_master_key_hex(),
            storage_dir=tmp_path / "vault",
        )
        app = create_app(vault=vault, db_path=tmp_path / "app.db")
        client = TestClient(app)

        eval_headers = _login(client, "evaluador", "Evaluador2026!")
        auditor_headers = _login(client, "auditor", "Auditor2026!")
        cargador_headers = _login(client, "cargador", "Cargador2026!")

        # RBAC: auditor y cargador bloqueados (403) en PUT y POST /test
        assert (
            client.put(
                "/api/v1/settings/openrouter",
                headers=auditor_headers,
                json={"reasoning_model": "openai/gpt-4o-mini"},
            ).status_code
            == 403
        )
        assert (
            client.post(
                "/api/v1/settings/openrouter/test",
                headers=cargador_headers,
                json={"api_key": "sk-or-v1-probe"},
            ).status_code
            == 403
        )

        # Auditor sí puede consultar configuración pública (sin secretos)
        assert client.get("/api/v1/settings/openrouter", headers=auditor_headers).status_code == 200

        # Test sin clave devuelve ok=False limpio
        res_empty = client.post(
            "/api/v1/settings/openrouter/test",
            headers=eval_headers,
            json={},
        )
        assert res_empty.status_code == 200
        assert res_empty.json()["ok"] is False

        # Test exitoso mockeado con httpx.MockTransport
        def _ok_transport(req: httpx.Request) -> httpx.Response:
            body = json.loads(req.content.decode("utf-8"))
            assert body["model"] == "openai/gpt-4o-mini"
            return httpx.Response(
                200,
                json={"choices": [{"message": {"role": "assistant", "content": "OK"}}]},
            )

        def _fake_builder(effective, settings=None, transport=None):
            return OpenRouterClient(
                api_key=effective["api_key"],
                reasoning_model=effective["reasoning_model"],
                transport=httpx.MockTransport(_ok_transport),
            )

        monkeypatch.setattr("app.api.routes.build_openrouter_client_from_config", _fake_builder)
        res_ok = client.post(
            "/api/v1/settings/openrouter/test",
            headers=eval_headers,
            json={
                "api_key": "sk-or-v1-candidate-123456",
                "reasoning_model": "openai/gpt-4o-mini",
            },
        )
        assert res_ok.status_code == 200
        body_ok = res_ok.json()
        assert body_ok["ok"] is True
        assert body_ok["source"] == "candidate_input"
        assert "sk-or-v1-candidate-123456" not in json.dumps(body_ok)

        # Test fallido HTTP 401 -> no expone la API key
        def _fail_builder(effective, settings=None, transport=None):
            return OpenRouterClient(
                api_key=effective["api_key"],
                reasoning_model=effective["reasoning_model"],
                transport=httpx.MockTransport(
                    lambda req: httpx.Response(401, json={"error": {"message": "Invalid key"}})
                ),
            )

        monkeypatch.setattr("app.api.routes.build_openrouter_client_from_config", _fail_builder)
        res_fail = client.post(
            "/api/v1/settings/openrouter/test",
            headers=eval_headers,
            json={"api_key": "sk-or-v1-bad-9999"},
        )
        assert res_fail.status_code == 200
        body_fail = res_fail.json()
        assert body_fail["ok"] is False
        assert "401" in body_fail["message"]
        assert "sk-or-v1-bad-9999" not in json.dumps(body_fail)
    finally:
        get_settings.cache_clear()
