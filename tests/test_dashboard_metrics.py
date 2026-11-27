"""Pruebas unitarias e integración para el endpoint y métricas reales del Dashboard."""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

from fastapi.testclient import TestClient

from app.db.database import CARACAS_TZ
from app.main import create_app
from app.security.vault import VaultService
from app.services.dashboard_metrics import DISCARD_CAUSE_LABELS, build_dashboard_summary
from app.services.evaluation_store import EvaluationJob, ProjectRecord


def _login_headers(client: TestClient, username: str, password: str) -> dict[str, str]:
    res = client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": password},
    )
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_dashboard_empty_database_and_rbac(tmp_path: Path) -> None:
    vault = VaultService(
        master_key=VaultService.generate_master_key_hex(),
        storage_dir=tmp_path / "vault",
    )
    app = create_app(vault=vault, db_path=tmp_path / "app.db")
    client = TestClient(app)

    # Sin autenticación debe retornar 401
    assert client.get("/api/v1/dashboard/summary").status_code == 401

    # Validación de query param days
    h_aud = _login_headers(client, "auditor", "Auditor2026!")
    assert client.get("/api/v1/dashboard/summary?days=0", headers=h_aud).status_code == 422
    assert client.get("/api/v1/dashboard/summary?days=400", headers=h_aud).status_code == 422

    # Todos los 4 roles RBAC tienen acceso de lectura al dashboard
    for user, pwd in [
        ("cargador", "Cargador2026!"),
        ("evaluador", "Evaluador2026!"),
        ("aprobador", "Aprobador2026!"),
        ("auditor", "Auditor2026!"),
    ]:
        headers = _login_headers(client, user, pwd)
        res = client.get("/api/v1/dashboard/summary?days=14", headers=headers)
        assert res.status_code == 200, res.text
        data = res.json()
        assert data["days"] == 14
        assert data["kpis"]["total_projects"] == 0
        assert data["kpis"]["discard_rate_pct"] == 0.0
        assert data["kpis"]["avg_evaluation_seconds"] is None
        assert data["kpis"]["estimated_savings_usd"] == 0.0
        assert len(data["discard_causes"]) == len(DISCARD_CAUSE_LABELS)
        assert len(data["evaluations_timeseries"]) == 14
        assert data["chain_integrity"]["chain_valid"] is True

    # Verifica que las consultas quedaron auditadas en bitácora
    audit_res = client.get("/api/v1/audit-logs", headers=h_aud)
    assert audit_res.status_code == 200
    actions = [e["action"] for e in audit_res.json()["entries"]]
    assert actions.count("dashboard.view") >= 4


def test_dashboard_real_decimal_metrics_and_causes(tmp_path: Path) -> None:
    vault = VaultService(
        master_key=VaultService.generate_master_key_hex(),
        storage_dir=tmp_path / "vault",
    )
    app = create_app(vault=vault, db_path=tmp_path / "app.db")
    mgr = app.state.evaluation_manager

    now_dt = datetime.now(CARACAS_TZ).replace(microsecond=0)
    t1_start = (now_dt - timedelta(days=2, seconds=30)).isoformat()
    t1_end = (now_dt - timedelta(days=2)).isoformat()
    t2_start = (now_dt - timedelta(seconds=10)).isoformat()
    t2_end = now_dt.isoformat()

    # Proyecto 1: Adjudicado, presupuesto 25000.50 vs TCO 23400.25 (ahorro +1600.25)
    p1_id = "proj001"
    ev1_id = "eval001"
    mgr.db.save_project(
        project_id=p1_id,
        name="Lab Informática A",
        location="Caracas",
        reference_budget_usd="25000.50",
        bcv_rate_usd_ves="50.00",
        status="Adjudicado",
        created_by="cargador",
        created_at=t1_start,
    )
    rep1 = {
        "evaluation_id": ev1_id,
        "bcv_rate_usd_ves": 50.0,
        "recommended": {"provider_name": "Proveedor Alpha", "tco_usd": 23400.25},
    }
    blob1 = vault.store_encrypted_file(
        data=json.dumps(rep1).encode("utf-8"),
        category="reports",
        original_filename="rep1.json",
    )
    mgr.db.save_evaluation(ev1_id, p1_id, "queued", t1_start)
    mgr.db.finish_evaluation(
        evaluation_id=ev1_id,
        status="completed",
        report_vault_path=blob1.relative_path,
        recommended_proposal_id="prop_a",
        valid_count=2,
        discarded_count=1,
        bcv_rate_usd_ves="50.00",
        finished_at=t1_end,
    )
    mgr.projects[p1_id] = ProjectRecord(
        project_id=p1_id,
        name="Lab Informática A",
        location="Caracas",
        reference_budget_usd=Decimal("25000.50"),
        bcv_rate_usd_ves=Decimal("50.00"),
        status="Adjudicado",
        created_at=t1_start,
        created_by="cargador",
        evaluation_ids=[ev1_id],
    )
    mgr.jobs[ev1_id] = EvaluationJob(
        evaluation_id=ev1_id,
        project_id=p1_id,
        status="completed",
        created_at=t1_start,
        finished_at=t1_end,
        done=True,
        report_vault_path=blob1.relative_path,
    )

    # Proyecto 2: Cerrado, presupuesto 10000.00 vs TCO 10500.00 (exceso -500.00)
    p2_id = "proj002"
    ev2_id = "eval002"
    mgr.db.save_project(
        project_id=p2_id,
        name="Lab Redes B",
        location="Valencia",
        reference_budget_usd="10000.00",
        bcv_rate_usd_ves="50.00",
        status="Cerrado",
        created_by="cargador",
        created_at=t2_start,
    )
    rep2 = {
        "evaluation_id": ev2_id,
        "bcv_rate_usd_ves": 50.0,
        "recommended": {"provider_name": "Proveedor Beta", "tco_usd": 10500.00},
    }
    blob2 = vault.store_encrypted_file(
        data=json.dumps(rep2).encode("utf-8"),
        category="reports",
        original_filename="rep2.json",
    )
    mgr.db.save_evaluation(ev2_id, p2_id, "queued", t2_start)
    mgr.db.finish_evaluation(
        evaluation_id=ev2_id,
        status="completed",
        report_vault_path=blob2.relative_path,
        recommended_proposal_id="prop_b",
        valid_count=1,
        discarded_count=2,
        bcv_rate_usd_ves="50.00",
        finished_at=t2_end,
    )
    mgr.projects[p2_id] = ProjectRecord(
        project_id=p2_id,
        name="Lab Redes B",
        location="Valencia",
        reference_budget_usd=Decimal("10000.00"),
        bcv_rate_usd_ves=Decimal("50.00"),
        status="Cerrado",
        created_at=t2_start,
        created_by="cargador",
        evaluation_ids=[ev2_id],
    )
    mgr.jobs[ev2_id] = EvaluationJob(
        evaluation_id=ev2_id,
        project_id=p2_id,
        status="completed",
        created_at=t2_start,
        finished_at=t2_end,
        done=True,
        report_vault_path=blob2.relative_path,
    )

    # Participaciones de proveedores y causas de descarte
    mgr.db.record_provider_participation(
        name="Proveedor Riesgoso SA",
        rif="J-12345678-9",
        city="Caracas",
        contact="ventas@riesgoso.ve",
        project_id=p1_id,
        evaluation_id=ev1_id,
        proposal_id="prop_r1",
        status="discarded",
        tco_usd="19000.00",
        discard_codes=["prompt_injection", "arithmetic_error"],
    )
    mgr.db.record_provider_participation(
        name="Proveedor Riesgoso SA",
        rif="J-12345678-9",
        city="Caracas",
        contact="ventas@riesgoso.ve",
        project_id=p2_id,
        evaluation_id=ev2_id,
        proposal_id="prop_r2",
        status="discarded",
        tco_usd="12000.00",
        discard_codes=["abusive_cost_or_terms"],
    )
    mgr.db.record_provider_participation(
        name="Proveedor Alpha",
        rif="J-99999999-1",
        city="Caracas",
        contact="",
        project_id=p1_id,
        evaluation_id=ev1_id,
        proposal_id="prop_a",
        status="valid",
        tco_usd="23400.25",
        discard_codes=[],
    )

    # Revisión humana y acta firmada
    mgr.db.add_human_review(
        evaluation_id=ev1_id,
        project_id=p1_id,
        proposal_id="prop_a",
        decision="Confirmar",
        notes="Aprobado por comité",
        reviewer_username="aprobador",
        reviewer_role="aprobador",
    )
    mgr.db.record_issued_document(
        seal_data={
            "seal_id": "SEAL-001",
            "evaluation_id": ev1_id,
            "doc_type": "oficio",
            "dossier_sha256": "a" * 64,
            "signature_b64": "sig",
            "public_key_fingerprint": "fp",
            "issued_at": now_dt.isoformat(),
        },
        pdf_sha256="b" * 64,
        issued_by="aprobador",
        summary={"project": "Lab Informática A"},
    )

    summary = build_dashboard_summary(mgr, days=7)
    kpis = summary["kpis"]
    assert kpis["total_projects"] == 2
    assert kpis["active_projects"] == 1
    assert kpis["adjudicated_projects"] == 1
    assert kpis["closed_projects"] == 1
    assert kpis["completed_evaluations"] == 2
    assert kpis["valid_proposals"] == 3
    assert kpis["discarded_proposals"] == 3
    assert kpis["discard_rate_pct"] == 50.0
    assert kpis["avg_evaluation_seconds"] == 20.0
    # Ahorro neto Decimal exacto: +1600.25 - 500.00 = 1100.25 USD -> 55012.50 Bs
    assert kpis["estimated_savings_usd"] == 1100.25
    assert kpis["estimated_savings_ves"] == 55012.50
    assert kpis["budget_compared_projects"] == 2
    assert kpis["prompt_injection_incidents"] == 1
    assert kpis["issued_documents_count"] == 1
    assert kpis["human_reviews_count"] == 1

    causes_map = {c["code"]: c["count"] for c in summary["discard_causes"]}
    assert causes_map["prompt_injection"] == 1
    assert causes_map["arithmetic_error"] == 1
    assert causes_map["abusive_cost_or_terms"] == 1
    assert causes_map["incomplete_scope"] == 0

    assert len(summary["top_risky_providers"]) == 1
    assert summary["top_risky_providers"][0]["name"] == "Proveedor Riesgoso SA"
    assert len(summary["tco_vs_budget"]) == 2
    assert len(summary["evaluations_timeseries"]) == 7
    assert summary["evaluations_timeseries"][-1]["completed"] == 1

    # Verificar vía HTTP también
    client = TestClient(app)
    headers = _login_headers(client, "evaluador", "Evaluador2026!")
    res = client.get("/api/v1/dashboard/summary?days=7", headers=headers)
    assert res.status_code == 200
    assert res.json()["kpis"]["estimated_savings_usd"] == 1100.25
