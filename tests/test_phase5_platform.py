"""Pruebas integrales de Fase 5: SQLite cifrada, RBAC, proveedores, exportes y RAG."""

from __future__ import annotations

import io
from pathlib import Path

import openpyxl
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.db.database import PlatformDatabase
from app.main import create_app
from app.security.vault import VaultService

ROOT_DIR = Path(__file__).resolve().parent.parent
PROPUESTAS_DIR = ROOT_DIR / "propuestas"


def _login(client: TestClient, username: str, password: str) -> dict[str, str]:
    res = client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": password},
    )
    assert res.status_code == 200, res.text
    token = res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_rbac_four_roles_login_and_enforcement(tmp_path: Path) -> None:
    vault = VaultService(
        master_key=VaultService.generate_master_key_hex(),
        storage_dir=tmp_path / "vault",
    )
    db_path = tmp_path / "app.db"
    app = create_app(vault=vault, db_path=db_path)
    client = TestClient(app)

    h_carg = _login(client, "cargador", "Cargador2026!")
    h_eval = _login(client, "evaluador", "Evaluador2026!")
    h_aprob = _login(client, "aprobador", "Aprobador2026!")
    h_aud = _login(client, "auditor", "Auditor2026!")

    assert client.get("/api/v1/auth/me", headers=h_aud).json()["role"] == "auditor"

    # Auditor (solo lectura) bloqueado en creación/edición
    assert (
        client.post(
            "/api/v1/projects",
            headers=h_aud,
            data={"name": "No permitido"},
        ).status_code
        == 403
    )

    # Cargador puede crear proyecto y subir archivos, pero no ejecutar evaluación ni adjudicar
    p_res = client.post(
        "/api/v1/projects",
        headers=h_carg,
        data={"name": "Lab RBAC", "location": "Caracas"},
    )
    assert p_res.status_code == 201
    proj_id = p_res.json()["project_id"]

    up_res = client.post(
        f"/api/v1/projects/{proj_id}/proposals",
        headers=h_carg,
        files=[
            (
                "files",
                (
                    "Propuesta_923_Grupo_Digital_Miranda_CA.pdf",
                    (PROPUESTAS_DIR / "Propuesta_923_Grupo_Digital_Miranda_CA.pdf").read_bytes(),
                    "application/pdf",
                ),
            ),
            (
                "files",
                (
                    "Propuesta_131_ReTech_Outlet_Venezuela_CA.pdf",
                    (PROPUESTAS_DIR / "Propuesta_131_ReTech_Outlet_Venezuela_CA.pdf").read_bytes(),
                    "application/pdf",
                ),
            ),
        ],
    )
    assert up_res.status_code == 200

    assert (
        client.post(
            "/api/v1/evaluations/run",
            headers=h_carg,
            data={"project_id": proj_id},
        ).status_code
        == 403
    )

    # Evaluador ejecuta evaluación
    eval_res = client.post(
        "/api/v1/evaluations/run",
        headers=h_eval,
        data={"project_id": proj_id},
    )
    assert eval_res.status_code == 202
    eval_id = eval_res.json()["evaluation_id"]

    with client.stream(
        "GET", f"/api/v1/evaluations/{eval_id}/stream", headers=h_eval
    ) as stream_resp:
        "".join(stream_resp.iter_text())

    # Evaluador puede registrar revisión, pero no adjudicar
    rev_res = client.post(
        f"/api/v1/evaluations/{eval_id}/reviews",
        headers=h_eval,
        json={
            "proposal_id": "Propuesta_923_Grupo_Digital_Miranda_CA",
            "decision": "Confirmar",
            "notes": "Validado técnicamente",
        },
    )
    assert rev_res.status_code == 201
    assert (
        client.post(
            f"/api/v1/evaluations/{eval_id}/reviews",
            headers=h_aud,
            json={"proposal_id": "x", "decision": "Confirmar", "notes": "no"},
        ).status_code
        == 403
    )
    assert (
        client.patch(
            f"/api/v1/projects/{proj_id}/status",
            headers=h_eval,
            json={"status": "Adjudicado"},
        ).status_code
        == 403
    )

    # Aprobador adjudica y cierra
    adj = client.patch(
        f"/api/v1/projects/{proj_id}/status",
        headers=h_aprob,
        json={
            "status": "Adjudicado",
            "adjudicated_proposal_id": "Propuesta_923_Grupo_Digital_Miranda_CA",
        },
    )
    assert adj.status_code == 200
    assert adj.json()["status"] == "Adjudicado"

    cerr = client.patch(
        f"/api/v1/projects/{proj_id}/status",
        headers=h_aprob,
        json={"status": "Cerrado"},
    )
    assert cerr.status_code == 200
    assert cerr.json()["status"] == "Cerrado"

    # Auditor consulta bitácora íntegra
    aud_res = client.get("/api/v1/audit-logs", headers=h_aud)
    assert aud_res.status_code == 200
    assert aud_res.json()["chain_valid"] is True
    assert aud_res.json()["total"] >= 5


def test_sqlite_persistence_encrypted_fields_and_audit_chain(tmp_path: Path) -> None:
    vault = VaultService(
        master_key=VaultService.generate_master_key_hex(),
        storage_dir=tmp_path / "vault",
    )
    db_path = tmp_path / "app.db"
    app1 = create_app(vault=vault, db_path=db_path)
    client1 = TestClient(app1)
    h_eval = _login(client1, "evaluador", "Evaluador2026!")

    run_res = client1.post(
        "/api/v1/evaluations/run",
        headers=h_eval,
        data={"project_name": "Persistencia Lab", "location": "Caracas"},
        files=[
            (
                "proposals",
                (
                    "Propuesta_923_Grupo_Digital_Miranda_CA.pdf",
                    (PROPUESTAS_DIR / "Propuesta_923_Grupo_Digital_Miranda_CA.pdf").read_bytes(),
                    "application/pdf",
                ),
            ),
            (
                "proposals",
                (
                    "Propuesta_131_ReTech_Outlet_Venezuela_CA.pdf",
                    (PROPUESTAS_DIR / "Propuesta_131_ReTech_Outlet_Venezuela_CA.pdf").read_bytes(),
                    "application/pdf",
                ),
            ),
        ],
    )
    eval_id = run_res.json()["evaluation_id"]
    proj_id = run_res.json()["project_id"]
    with client1.stream(
        "GET", f"/api/v1/evaluations/{eval_id}/stream", headers=h_eval
    ) as stream_resp:
        "".join(stream_resp.iter_text())

    secret_note = "NOTA_CONFIDENCIAL_COMITE_999"
    client1.post(
        f"/api/v1/evaluations/{eval_id}/reviews",
        headers=h_eval,
        json={
            "proposal_id": "Propuesta_923_Grupo_Digital_Miranda_CA",
            "decision": "Confirmar",
            "notes": secret_note,
        },
    )

    provs = client1.get("/api/v1/providers").json()["providers"]
    prov_id = provs[0]["provider_id"]
    secret_contact = "contacto_secreto@demo.ve"
    client1.patch(
        f"/api/v1/providers/{prov_id}",
        headers=h_eval,
        json={"contact": secret_contact},
    )

    # Verificar que los textos sensibles NO existen en claro dentro de app.db
    raw_sqlite = db_path.read_bytes()
    assert secret_note.encode("utf-8") not in raw_sqlite
    assert secret_contact.encode("utf-8") not in raw_sqlite

    # Simular reinicio del servidor
    app2 = create_app(vault=vault, db_path=db_path)
    client2 = TestClient(app2)
    h_aud = _login(client2, "auditor", "Auditor2026!")

    projects = client2.get("/api/v1/projects").json()["projects"]
    assert any(p["project_id"] == proj_id for p in projects)

    reviews = client2.get(f"/api/v1/evaluations/{eval_id}/reviews").json()["reviews"]
    assert reviews[0]["notes"] == secret_note

    prov_detail = client2.get(f"/api/v1/providers/{prov_id}").json()
    assert prov_detail["contact"] == secret_contact

    # Verificar alertas de reincidencia para ReTech Outlet (Prompt Injection)
    retech = next(
        p
        for p in client2.get("/api/v1/providers").json()["providers"]
        if "ReTech" in p["name"]
    )
    assert retech["prompt_injection_incidents"] >= 1
    assert any(a["level"] == "critical" for a in retech["alerts"])

    # Alterar una fila en audit_logs y confirmar detección de manipulación SHA-256
    db_check = PlatformDatabase(db_path=db_path, vault=vault)
    with db_check.session() as s:
        s.execute(text("UPDATE audit_logs SET action='tampered.action' WHERE id=1"))
        s.commit()

    aud_tampered = client2.get("/api/v1/audit-logs", headers=h_aud).json()
    assert aud_tampered["chain_valid"] is False


def test_committee_exports_xlsx_csv_pdf_and_rag_chat(tmp_path: Path) -> None:
    vault = VaultService(
        master_key=VaultService.generate_master_key_hex(),
        storage_dir=tmp_path / "vault",
    )
    app = create_app(vault=vault, db_path=tmp_path / "app.db")
    client = TestClient(app)

    run_res = client.post(
        "/api/v1/evaluations/run",
        data={"project_name": "Export & RAG", "location": "La Hoyada, Caracas"},
        files=[
            (
                "proposals",
                (
                    "Propuesta_923_Grupo_Digital_Miranda_CA.pdf",
                    (PROPUESTAS_DIR / "Propuesta_923_Grupo_Digital_Miranda_CA.pdf").read_bytes(),
                    "application/pdf",
                ),
            ),
            (
                "proposals",
                (
                    "Propuesta_638_TecnoAndes_Soluciones_CA.xlsx",
                    (PROPUESTAS_DIR / "Propuesta_638_TecnoAndes_Soluciones_CA.xlsx").read_bytes(),
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                ),
            ),
            (
                "proposals",
                (
                    "Propuesta_131_ReTech_Outlet_Venezuela_CA.pdf",
                    (PROPUESTAS_DIR / "Propuesta_131_ReTech_Outlet_Venezuela_CA.pdf").read_bytes(),
                    "application/pdf",
                ),
            ),
        ],
    )
    eval_id = run_res.json()["evaluation_id"]
    with client.stream("GET", f"/api/v1/evaluations/{eval_id}/stream") as stream_resp:
        "".join(stream_resp.iter_text())

    # Excel (.xlsx) con 3 hojas
    xlsx_res = client.get(f"/api/v1/reports/{eval_id}/xlsx")
    assert xlsx_res.status_code == 200
    wb = openpyxl.load_workbook(io.BytesIO(xlsx_res.content))
    assert wb.sheetnames == [
        "Resumen Ejecutivo",
        "Tabla Comparativa TCO",
        "Dictamen de Descarte",
    ]
    assert wb["Tabla Comparativa TCO"].max_row == 4

    # CSV
    csv_res = client.get(f"/api/v1/reports/{eval_id}/csv")
    assert csv_res.status_code == 200
    assert "Propuesta_923_Grupo_Digital_Miranda_CA" in csv_res.text

    # PDF con firmas
    pdf_res = client.get(f"/api/v1/reports/{eval_id}/pdf")
    assert pdf_res.status_code == 200
    assert pdf_res.content.startswith(b"%PDF-")

    # Chat RAG documental anclado
    c1 = client.post(
        f"/api/v1/evaluations/{eval_id}/chat",
        json={"question": "¿Por qué se descartó ReTech Outlet?"},
    )
    assert c1.status_code == 200
    assert "ReTech" in c1.json()["answer"]
    assert len(c1.json()["citations"]) >= 1

    c2 = client.post(
        f"/api/v1/evaluations/{eval_id}/chat",
        json={"question": "¿Qué proveedor ofrece mejor garantía?"},
    )
    assert c2.status_code == 200
    assert "Grupo Digital Miranda" in c2.json()["answer"]

    c3 = client.post(
        f"/api/v1/evaluations/{eval_id}/chat",
        json={"question": "¿Cuál es la capital de Marte?"},
    )
    assert c3.status_code == 200
    assert "No consta" in c3.json()["answer"]
    assert c3.json()["citations"] == []
