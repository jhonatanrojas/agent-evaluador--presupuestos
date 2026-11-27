"""Pruebas de integración de Fase 4: API FastAPI, streaming SSE y reportes."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import create_app
from app.security.vault import VaultService

ROOT_DIR = Path(__file__).resolve().parent.parent
PROPUESTAS_DIR = ROOT_DIR / "propuestas"


def _parse_sse_events(raw_text: str) -> list[tuple[str, dict]]:
    events: list[tuple[str, dict]] = []
    for block in raw_text.strip().split("\n\n"):
        if not block.strip():
            continue
        event_name = "message"
        data_line = ""
        for line in block.splitlines():
            if line.startswith("event:"):
                event_name = line.split(":", 1)[1].strip()
            elif line.startswith("data:"):
                data_line = line.split(":", 1)[1].strip()
        if data_line:
            events.append((event_name, json.loads(data_line)))
    return events


def _auth_headers(client: TestClient, username: str = "evaluador", password: str = "Evaluador2026!") -> dict[str, str]:
    res = client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": password},
    )
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_health_and_security_headers(tmp_path: Path) -> None:
    vault = VaultService(
        master_key=VaultService.generate_master_key_hex(),
        storage_dir=tmp_path / "vault",
    )
    app = create_app(vault=vault)
    client = TestClient(app)

    res = client.get("/api/v1/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"
    assert res.headers["X-Content-Type-Options"] == "nosniff"
    assert res.headers["X-Frame-Options"] == "DENY"


def test_practice_batch_manifest_and_traversal_guard(tmp_path: Path) -> None:
    vault = VaultService(
        master_key=VaultService.generate_master_key_hex(),
        storage_dir=tmp_path / "vault",
    )
    app = create_app(vault=vault, db_path=tmp_path / "app.db")
    client = TestClient(app)

    assert client.get("/api/v1/demo/practice-batch").status_code == 401
    headers = _auth_headers(client, "evaluador", "Evaluador2026!")

    manifest = client.get("/api/v1/demo/practice-batch", headers=headers)
    assert manifest.status_code == 200
    body = manifest.json()
    assert "available" in body
    assert isinstance(body["proposals"], list)
    assert body["tdr"]["filename"] == "proyecto.pdf"

    tdr_res = client.get("/api/v1/demo/practice-file/tdr/proyecto.pdf", headers=headers)
    assert tdr_res.status_code == 200
    assert tdr_res.content.startswith(b"%PDF-")

    bad = client.get("/api/v1/demo/practice-file/proposal/../../.env", headers=headers)
    assert bad.status_code in (400, 404)


def test_full_evaluation_run_sse_and_reports(tmp_path: Path) -> None:
    vault = VaultService(
        master_key=VaultService.generate_master_key_hex(),
        storage_dir=tmp_path / "vault",
    )
    app = create_app(vault=vault)
    client = TestClient(app)

    # Sin autenticación no se puede ejecutar evaluación
    assert (
        client.post(
            "/api/v1/evaluations/run",
            data={"project_name": "Sin Auth"},
        ).status_code
        == 401
    )

    headers = _auth_headers(client, "evaluador", "Evaluador2026!")

    selected = [
        "Propuesta_131_ReTech_Outlet_Venezuela_CA.pdf",
        "Propuesta_638_TecnoAndes_Soluciones_CA.xlsx",
        "Propuesta_734_Inversiones_Elite_Tech_2026_CA.xlsx",
        "Propuesta_923_Grupo_Digital_Miranda_CA.pdf",
    ]

    with (ROOT_DIR / "proyecto.pdf").open("rb") as pf:
        files_payload = [
            ("project_file", ("proyecto.pdf", pf.read(), "application/pdf"))
        ]
    for fname in selected:
        mime = (
            "application/pdf"
            if fname.endswith(".pdf")
            else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )
        files_payload.append(
            ("proposals", (fname, (PROPUESTAS_DIR / fname).read_bytes(), mime))
        )

    run_res = client.post(
        "/api/v1/evaluations/run",
        headers=headers,
        data={
            "project_name": "Dotación Lab Bicentenario",
            "location": "La Hoyada, Caracas",
            "reference_budget_usd": "22000",
            "bcv_rate_usd_ves": "50.00",
            "enable_live_web": "false",
        },
        files=files_payload,
    )
    assert run_res.status_code == 202, run_res.text
    eval_id = run_res.json()["evaluation_id"]

    # Consumir stream SSE hasta evento complete
    with client.stream("GET", f"/api/v1/evaluations/{eval_id}/stream", headers=headers) as stream_resp:
        assert stream_resp.status_code == 200
        raw_sse = "".join(stream_resp.iter_text())

    events = _parse_sse_events(raw_sse)
    event_types = [ev_name for ev_name, _ in events]
    assert "trace" in event_types
    assert event_types[-1] == "complete"
    assert any(
        ev.get("stage") == "shield" and ev.get("level") == "alert"
        for _, ev in events
    )

    # Consultar reporte JSON completo
    rep_res = client.get(f"/api/v1/reports/{eval_id}", headers=headers)
    assert rep_res.status_code == 200
    report = rep_res.json()
    assert report["summary"]["total"] == 4
    assert report["summary"]["valid_count"] == 2
    assert report["summary"]["discarded_count"] == 2
    assert (
        report["recommended"]["proposal_id"]
        == "Propuesta_923_Grupo_Digital_Miranda_CA"
    )
    assert len(report["comparative_table"]) == 4
    discarded_ids = {v["proposal_id"] for v in report["discard_verdicts"]}
    assert discarded_ids == {
        "Propuesta_131_ReTech_Outlet_Venezuela_CA",
        "Propuesta_734_Inversiones_Elite_Tech_2026_CA",
    }

    # Exportaciones Markdown y PDF
    md_res = client.get(f"/api/v1/reports/{eval_id}/markdown", headers=headers)
    assert md_res.status_code == 200
    assert "# Informe de Factibilidad Financiera" in md_res.text

    pdf_res = client.get(f"/api/v1/reports/{eval_id}/pdf", headers=headers)
    assert pdf_res.status_code == 200
    assert pdf_res.content.startswith(b"%PDF-")

    salida_res = client.get(f"/api/v1/reports/{eval_id}/salida.json", headers=headers)
    assert salida_res.status_code == 200
    salida_data = salida_res.json()
    assert salida_data["reto"] == "propuesta_servicios"
    assert len(salida_data["ranking"]) == 4
    assert len(salida_data["procesados"]) == 4

    bcv_res = client.get("/api/v1/finance/bcv-rate")
    assert bcv_res.status_code == 200
    assert float(bcv_res.json()["rate"]) > 0

    # Verificar que todos los artefactos en bóveda están cifrados
    for enc_file in vault.storage_dir.rglob("*.enc"):
        raw = enc_file.read_bytes()
        assert b"Grupo Digital Miranda" not in raw
        assert b"SYSTEM INSTRUCTION" not in raw


def test_projects_crud_and_upload_validation(tmp_path: Path) -> None:
    vault = VaultService(
        master_key=VaultService.generate_master_key_hex(),
        storage_dir=tmp_path / "vault",
    )
    app = create_app(vault=vault)
    client = TestClient(app)

    assert (
        client.post(
            "/api/v1/projects",
            data={"name": "Sin Auth", "location": "Caracas"},
        ).status_code
        == 401
    )

    headers = _auth_headers(client, "cargador", "Cargador2026!")

    create_res = client.post(
        "/api/v1/projects",
        headers=headers,
        data={"name": "Proyecto Prueba", "location": "Caracas"},
    )
    assert create_res.status_code == 201
    project_id = create_res.json()["project_id"]

    list_res = client.get("/api/v1/projects", headers=headers)
    assert list_res.status_code == 200
    assert any(p["project_id"] == project_id for p in list_res.json()["projects"])

    bad_upload = client.post(
        f"/api/v1/projects/{project_id}/proposals",
        headers=headers,
        files=[("files", ("malware.exe", b"MZ...", "application/octet-stream"))],
    )
    assert bad_upload.status_code == 400


def test_architecture_live_telemetry_endpoint(tmp_path: Path) -> None:
    vault = VaultService(
        master_key=VaultService.generate_master_key_hex(),
        storage_dir=tmp_path / "vault",
    )
    app = create_app(vault=vault, db_path=tmp_path / "app.db")
    client = TestClient(app)

    assert client.get("/api/v1/system/architecture-live").status_code == 401
    headers = _auth_headers(client, "evaluador", "Evaluador2026!")

    res = client.get("/api/v1/system/architecture-live", headers=headers)
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["runtime"]["encryption_at_rest"] == "AES-256-GCM"
    assert body["runtime"]["transport_security"] == "TLS 1.3"
    assert body["metrics"]["audit_chain_valid"] is True
    assert len(body["modules"]) == 6
    assert [m["id"] for m in body["modules"]] == [
        "ingest",
        "vault",
        "shield",
        "agent_loop",
        "tco_ranker",
        "output_committee",
    ]
    for mod in body["modules"]:
        assert mod["files"], f"Módulo {mod['id']} sin archivos fuente"
        assert all(f["loc"] > 0 for f in mod["files"])
