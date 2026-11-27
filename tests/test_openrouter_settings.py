"""Pruebas de configuración segura de OpenRouter (precedencia .env/BD, cifrado, test y RBAC)."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest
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


def test_market_sources_settings_validation_encryption_rbac_and_reset(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-v1-test-market-123456")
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
        auditor_headers = _login(client, "auditor", "Auditor2026!")

        # 1. Defaults neutros preservados
        res_get = client.get("/api/v1/settings/openrouter", headers=auditor_headers)
        assert res_get.status_code == 200
        d = res_get.json()
        assert d["market_region_mode"] == "global_default"
        assert d["include_ve_portals"] is False
        assert d["selected_ve_portals"] == []
        assert d["custom_market_domains"] == []
        assert d["import_markup_pct"] == 0.0
        assert d["has_custom_market_override"] is False
        assert "mercadolibre.com.ve" in d["ve_portal_presets"]

        # 2. Validaciones de seguridad sobre dominios personalizados y markup
        for bad_domain in (
            "https://evil.com/admin",
            "127.0.0.1",
            "localhost",
            "bad domain.com",
            "secret.internal",
        ):
            bad_res = client.put(
                "/api/v1/settings/openrouter",
                headers=eval_headers,
                json={"custom_market_domains": [bad_domain]},
            )
            assert bad_res.status_code == 400, f"Debió rechazar {bad_domain}"

        assert (
            client.put(
                "/api/v1/settings/openrouter",
                headers=eval_headers,
                json={"import_markup_pct": 150.0},
            ).status_code
            == 400
        )

        # 3. Auditor bloqueado en escritura (403)
        assert (
            client.put(
                "/api/v1/settings/openrouter",
                headers=auditor_headers,
                json={"market_region_mode": "venezuela_mix"},
            ).status_code
            == 403
        )

        # 4. Guardado válido cifrado AES-256-GCM en SQLite + normalización
        put_res = client.put(
            "/api/v1/settings/openrouter",
            headers=eval_headers,
            json={
                "market_region_mode": "venezuela_mix",
                "include_ve_portals": True,
                "selected_ve_portals": ["mercadolibre.com.ve", "soytechno.com"],
                "custom_market_domains": ["https://www.mayorista.com.ve/", "tienda-ti.com"],
                "import_markup_pct": 12.5,
            },
        )
        assert put_res.status_code == 200, put_res.text
        updated = put_res.json()
        assert updated["market_region_mode"] == "venezuela_mix"
        assert updated["include_ve_portals"] is True
        assert updated["selected_ve_portals"] == ["mercadolibre.com.ve", "soytechno.com"]
        assert updated["custom_market_domains"] == ["mayorista.com.ve", "tienda-ti.com"]
        assert updated["import_markup_pct"] == 12.5
        assert updated["has_custom_market_override"] is True

        raw_db_bytes = db_path.read_bytes()
        assert b"mayorista.com.ve" not in raw_db_bytes

        # 5. Reset solo de mercado mantiene intacta la configuración OpenRouter
        rst_res = client.put(
            "/api/v1/settings/openrouter",
            headers=eval_headers,
            json={"reset_market_defaults": True},
        )
        assert rst_res.status_code == 200
        rst = rst_res.json()
        assert rst["market_region_mode"] == "global_default"
        assert rst["include_ve_portals"] is False
        assert rst["custom_market_domains"] == []
        assert rst["import_markup_pct"] == 0.0
        assert rst["configured"] is True
    finally:
        get_settings.cache_clear()


@pytest.mark.asyncio
async def test_market_search_default_unchanged_and_custom_portals_filter_bait_prices(
    tmp_path: Path,
) -> None:
    from decimal import Decimal
    from app.models.proposal import LineItem
    from app.services.market_search import MarketPriceResearcher

    vault = VaultService(
        master_key=VaultService.generate_master_key_hex(),
        storage_dir=tmp_path / "vault",
    )
    seen_queries: list[str] = []

    def _handler(request: httpx.Request) -> httpx.Response:
        q = request.url.params.get("q", "")
        seen_queries.append(q)
        if "site:" in q:
            # Portal VE incluye anuncio gancho de $15 que debe filtrarse y oferta real $1,420
            html = """
            <html><body>
              <a class="result__a" href="https://articulo.mercadolibre.com.ve/pc-bait">Workstation Ryzen 5 Inicial - $15.00</a>
              <div class="result__snippet">Solo reserva inicial $15.00 USD</div>
              <a class="result__a" href="https://soytechno.com/workstation-ryzen">Workstation Ryzen 5 - $1,420.00</a>
              <div class="result__snippet">Disponible en Caracas por $1,420.00</div>
            </body></html>
            """
            return httpx.Response(200, text=html)
        html = """
        <html><body>
          <a class="result__a" href="https://amazon.com/pc1">Workstation Ryzen 5 - $1,300.00</a>
          <div class="result__snippet">Precio retail $1,300.00 USD</div>
        </body></html>
        """
        return httpx.Response(200, text=html)

    item = LineItem(
        item_name="Workstation Ryzen 5 7600",
        specification="16GB DDR5 RTX 4060",
        quantity=Decimal("1"),
        unit_price=Decimal("1500.00"),
    )

    # A. Por defecto: 1 sola consulta global, idéntica al comportamiento base
    default_researcher = MarketPriceResearcher(
        vault=vault,
        transport=httpx.MockTransport(_handler),
        enable_live_web=True,
    )
    ref_default = await default_researcher.research_item(item)
    assert len(seen_queries) == 1
    assert "site:" not in seen_queries[0]
    assert ref_default.market_reference_usd == Decimal("1300.00")

    # B. Con portales VE + custom domain + markup 10%: consulta complementaria, filtra $15 y aplica 10%
    seen_queries.clear()
    ve_researcher = MarketPriceResearcher(
        vault=vault,
        transport=httpx.MockTransport(_handler),
        enable_live_web=True,
        market_region_mode="venezuela_mix",
        include_ve_portals=True,
        selected_ve_portals=["mercadolibre.com.ve"],
        custom_market_domains=["soytechno.com"],
        import_markup_pct=10.0,
    )
    ref_ve = await ve_researcher.research_item(item)
    assert len(seen_queries) == 2
    assert "site:mercadolibre.com.ve" in seen_queries[1]
    assert "site:soytechno.com" in seen_queries[1]
    # Mediana entre $1,300 y $1,420 = $1,360 (el gancho de $15 quedó descartado) * 1.10 = $1,496.00
    assert ref_ve.market_reference_usd == Decimal("1496.00")
    assert any("soytechno.com" in s.get("url", "") for s in ref_ve.sources)
