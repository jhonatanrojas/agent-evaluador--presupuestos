"""Pruebas de Fase 6: TLS 1.3 (Caddy), cabeceras de seguridad, Docker/scripts y README."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.main import create_app
from app.security.auth_rbac import create_access_token
from app.security.vault import VaultService

ROOT_DIR = Path(__file__).resolve().parent.parent


def test_caddyfile_enforces_tls13_security_headers_and_sse() -> None:
    caddy = (ROOT_DIR / "caddy" / "Caddyfile").read_text(encoding="utf-8")
    assert "protocols tls1.3" in caddy
    assert "Strict-Transport-Security" in caddy
    assert "Content-Security-Policy" in caddy
    assert 'X-Frame-Options "DENY"' in caddy
    assert 'X-Content-Type-Options "nosniff"' in caddy
    assert "flush_interval -1" in caddy


def test_api_emits_csp_and_no_store_on_sensitive_routes(tmp_path: Path) -> None:
    vault = VaultService(
        master_key=VaultService.generate_master_key_hex(),
        storage_dir=tmp_path / "vault",
    )
    app = create_app(vault=vault, db_path=tmp_path / "app.db")
    client = TestClient(app)

    res_health = client.get("/api/v1/health")
    assert res_health.status_code == 200
    assert "Content-Security-Policy" in res_health.headers
    assert res_health.headers["X-Frame-Options"] == "DENY"
    assert res_health.headers["X-Content-Type-Options"] == "nosniff"

    token = create_access_token(
        username="auditor",
        full_name="Auditoría",
        role="auditor",
        secret_key=app.state.jwt_secret,
    )
    res_audit = client.get(
        "/api/v1/audit-logs", headers={"Authorization": f"Bearer {token}"}
    )
    assert res_audit.status_code == 200
    assert res_audit.headers.get("Cache-Control") == "no-store"


def test_docker_and_local_scripts_exist() -> None:
    expected = [
        ROOT_DIR / "docker-compose.yml",
        ROOT_DIR / "backend" / "Dockerfile",
        ROOT_DIR / "frontend" / "Dockerfile",
        ROOT_DIR / "frontend" / "nginx.conf",
        ROOT_DIR / "scripts" / "start_local.sh",
        ROOT_DIR / "scripts" / "run_batch.sh",
        ROOT_DIR / "pytest.ini",
    ]
    for path in expected:
        assert path.is_file(), f"Falta archivo de despliegue: {path}"

    dockerfile_back = (ROOT_DIR / "backend" / "Dockerfile").read_text(encoding="utf-8")
    assert "USER appuser" in dockerfile_back


def test_readme_has_six_mandatory_gitlab_sections() -> None:
    readme = (ROOT_DIR / "README.md").read_text(encoding="utf-8")
    required_headings = [
        "# propuesta_servicios",
        "## Participantes",
        "## Descripción del proyecto",
        "## Alcance",
        "## Requerimientos del sistema",
        "## Paso a paso de instalación / despliegue",
    ]
    positions = [readme.index(h) for h in required_headings]
    assert positions == sorted(positions)
    for participant in ("Anyelser Perez", "Jhonatan Rojas", "Johandry Rojas"):
        assert participant in readme
