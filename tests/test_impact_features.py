"""Pruebas de las 5 mejoras de impacto: Rayos X Forense, QR/Ed25519, Colusión y Oficio PDF."""

from __future__ import annotations

import io
from datetime import datetime, timezone
from pathlib import Path

import openpyxl
from fastapi.testclient import TestClient

from app.main import create_app
from app.models.proposal import IngestedProposal, InjectionReport
from app.security.vault import VaultService
from app.services.collusion_detector import analyze_batch_collusion

ROOT_DIR = Path(__file__).resolve().parent.parent
PROPUESTAS_DIR = ROOT_DIR / "propuestas"


def _login(client: TestClient, username: str, password: str) -> dict[str, str]:
    res = client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": password},
    )
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_xray_pdf_seal_qr_ed25519_verify_and_oficio(tmp_path: Path) -> None:
    vault = VaultService(
        master_key=VaultService.generate_master_key_hex(),
        storage_dir=tmp_path / "vault",
    )
    db_path = tmp_path / "app.db"
    app = create_app(vault=vault, db_path=db_path)
    client = TestClient(app)
    headers = _login(client, "evaluador", "Evaluador2026!")

    run_res = client.post(
        "/api/v1/evaluations/run",
        headers=headers,
        data={
            "project_name": "Lab Rayos X y QR",
            "location": "La Hoyada, Caracas",
            "bcv_rate_usd_ves": "50.00",
            "enable_live_web": "false",
        },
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
    assert run_res.status_code == 202, run_res.text
    eval_id = run_res.json()["evaluation_id"]

    with client.stream("GET", f"/api/v1/evaluations/{eval_id}/stream", headers=headers) as s:
        "".join(s.iter_text())

    # 1. Rayos X Forense: Preview PNG + Overlays en Propuesta_131 (Prompt Injection oculto)
    preview_res = client.get(
        f"/api/v1/evaluations/{eval_id}/proposals/Propuesta_131_ReTech_Outlet_Venezuela_CA/preview?page=1",
        headers=headers,
    )
    assert preview_res.status_code == 200
    assert preview_res.content.startswith(b"\x89PNG\r\n\x1a\n")

    xray_res = client.get(
        f"/api/v1/evaluations/{eval_id}/proposals/Propuesta_131_ReTech_Outlet_Venezuela_CA/xray?page=1",
        headers=headers,
    )
    assert xray_res.status_code == 200
    xray = xray_res.json()
    assert xray["preview_available"] is True
    assert len(xray["overlays"]["injections"]) >= 1
    inj_rect = xray["overlays"]["injections"][0]["rect"]
    assert 0 <= inj_rect["x"] <= 100 and 0 <= inj_rect["y"] <= 100

    # 2. PDF Ejecutivo con Sello QR + Ed25519 y Verificador (/verify/document)
    pdf_res = client.get(f"/api/v1/reports/{eval_id}/pdf", headers=headers)
    assert pdf_res.status_code == 200
    assert pdf_res.content.startswith(b"%PDF-")
    seal_id = pdf_res.headers.get("X-SIAE-Seal-Id")
    assert seal_id and seal_id.startswith("ACTA-")

    seal_check = client.get(f"/api/v1/verify/seal/{seal_id}")
    assert seal_check.status_code == 200
    assert seal_check.json()["authentic"] is True
    assert seal_check.json()["ed25519_valid"] is True

    verify_ok = client.post(
        "/api/v1/verify/document",
        files=[("file", ("informe.pdf", pdf_res.content, "application/pdf"))],
    )
    assert verify_ok.status_code == 200
    assert verify_ok.json()["authentic"] is True
    assert verify_ok.json()["status"] == "authentic"

    # Alterar 1 byte del PDF y verificar detección de adulteración
    tampered_pdf = pdf_res.content[:-1] + (b"0" if pdf_res.content[-1:] != b"0" else b"1")
    verify_bad = client.post(
        "/api/v1/verify/document",
        files=[("file", ("informe_alterado.pdf", tampered_pdf, "application/pdf"))],
    )
    assert verify_bad.status_code == 200
    assert verify_bad.json()["authentic"] is False
    assert verify_bad.json()["status"] == "tampered"

    # 3. Oficio Oficial de Adjudicación PDF también sellado y verificable
    oficio_res = client.get(f"/api/v1/reports/{eval_id}/oficio-pdf", headers=headers)
    assert oficio_res.status_code == 200
    assert oficio_res.content.startswith(b"%PDF-")
    assert oficio_res.headers.get("X-SIAE-Seal-Id", "").startswith("OFIC-")

    verify_oficio = client.post(
        "/api/v1/verify/document",
        files=[("file", ("oficio.pdf", oficio_res.content, "application/pdf"))],
    )
    assert verify_oficio.status_code == 200
    assert verify_oficio.json()["authentic"] is True

    # 4. Cero texto plano sensible filtrado en SQLite (app.db)
    raw_sqlite = db_path.read_bytes()
    assert b"Grupo Digital Miranda" not in raw_sqlite
    assert b"ReTech" not in raw_sqlite


def test_collusion_detector_flags_shared_author_and_cover_bidding() -> None:
    def _build_xlsx(author: str, created_dt: datetime) -> bytes:
        wb = openpyxl.Workbook()
        wb.properties.creator = author
        wb.properties.created = created_dt
        ws = wb.active
        ws["A1"] = "Cotización"
        buf = io.BytesIO()
        wb.save(buf)
        return buf.getvalue()

    ts = datetime(2026, 11, 26, 14, 0, 0, tzinfo=timezone.utc)
    raw_a = _build_xlsx("Carlos Mendoza", ts)
    raw_b = _build_xlsx("Carlos Mendoza", ts)

    prop_a = IngestedProposal(
        proposal_id="Propuesta_A",
        filename="Propuesta_A.xlsx",
        source_format="xlsx",
        sha256="a" * 64,
        vault_blob_path="proposals/a.enc",
        injection_report=InjectionReport(),
        provider_name="Empresa Alfa C.A.",
        provider_rif="J-11111111-1",
        declared_total=10000,
    )
    prop_b = IngestedProposal(
        proposal_id="Propuesta_B",
        filename="Propuesta_B.xlsx",
        source_format="xlsx",
        sha256="b" * 64,
        vault_blob_path="proposals/b.enc",
        injection_report=InjectionReport(),
        provider_name="Empresa Beta C.A.",
        provider_rif="J-22222222-2",
        declared_total=11000,  # +10% exacto
    )

    res = analyze_batch_collusion(
        ingested_by_id={"Propuesta_A": prop_a, "Propuesta_B": prop_b},
        raw_files_by_id={
            "Propuesta_A": ("Propuesta_A.xlsx", raw_a),
            "Propuesta_B": ("Propuesta_B.xlsx", raw_b),
        },
        comparative_rows=[
            {"proposal_id": "Propuesta_A", "declared_total_usd": 10000.0, "status": "valid"},
            {"proposal_id": "Propuesta_B", "declared_total_usd": 11000.0, "status": "valid"},
        ],
    )
    assert res["risk_level"] == "high"
    signals = {f["signal"] for f in res["findings"]}
    assert "Autor interno compartido" in signals
    assert "Escalonamiento +10%" in signals


def test_analyze_context_pdf_with_llm_and_fallback_and_size_limit(tmp_path: Path) -> None:
    import asyncio
    from app.services.context_analyzer import analyze_project_context_pdf
    from app.services.openrouter_client import OpenRouterError

    vault = VaultService(
        master_key=VaultService.generate_master_key_hex(),
        storage_dir=tmp_path / "vault",
    )
    app = create_app(vault=vault, db_path=tmp_path / "app.db")
    client = TestClient(app)
    headers = _login(client, "evaluador", "Evaluador2026!")

    pdf_path = ROOT_DIR / "doc_hack" / "proyecto.pdf"
    if not pdf_path.exists():
        pdf_path = ROOT_DIR / "proyecto.pdf"
    pdf_bytes = pdf_path.read_bytes()

    # 1. Sin LLM configurado -> HTTP 200 fallback determinista no bloqueante
    app.state.evaluation_manager.openrouter_client = None
    res_no_llm = client.post(
        "/api/v1/projects/analyze-context",
        headers=headers,
        files={"project_file": ("proyecto.pdf", pdf_bytes, "application/pdf")},
    )
    assert res_no_llm.status_code == 200, res_no_llm.text
    body_no_llm = res_no_llm.json()
    assert body_no_llm["mode"] == "deterministic_fallback"
    assert body_no_llm["llm_used"] is False
    assert body_no_llm["project_name"]
    assert body_no_llm["summary"]

    # 2. LLM activo mockeado -> HTTP 200 resumen IA
    class _WorkingLLM:
        def is_configured(self) -> bool:
            return True

        async def chat_json(self, system_prompt: str, user_prompt: str, temperature: float = 0.0):
            assert "proyecto.pdf" in user_prompt
            return {
                "project_name": "Dotación Integral Laboratorio IA",
                "location": "Caracas, Distrito Capital",
                "reference_budget_usd": 24500.5,
                "summary": "Adquisición de 10 estaciones de trabajo y 1 estación docente con protección eléctrica.",
                "scope_highlights": ["10 PCs estudiante", "1 PC docente"],
            }

    app.state.evaluation_manager.openrouter_client = _WorkingLLM()
    res_llm = client.post(
        "/api/v1/projects/analyze-context",
        headers=headers,
        files={"project_file": ("proyecto.pdf", pdf_bytes, "application/pdf")},
    )
    assert res_llm.status_code == 200, res_llm.text
    body_llm = res_llm.json()
    assert body_llm["mode"] == "llm"
    assert body_llm["llm_used"] is True
    assert body_llm["project_name"] == "Dotación Integral Laboratorio IA"
    assert body_llm["location"] == "Caracas, Distrito Capital"
    assert body_llm["reference_budget_usd"] == 24500.5

    # 3. LLM falla con error -> HTTP 200 fallback no bloqueante
    class _FailingLLM:
        def is_configured(self) -> bool:
            return True

        async def chat_json(self, system_prompt: str, user_prompt: str, temperature: float = 0.0):
            raise OpenRouterError("Simulated HTTP 500 upstream")

    app.state.evaluation_manager.openrouter_client = _FailingLLM()
    res_fail_llm = client.post(
        "/api/v1/projects/analyze-context",
        headers=headers,
        files={"project_file": ("proyecto.pdf", pdf_bytes, "application/pdf")},
    )
    assert res_fail_llm.status_code == 200, res_fail_llm.text
    body_fail = res_fail_llm.json()
    assert body_fail["mode"] == "deterministic_fallback"
    assert body_fail["llm_used"] is False
    assert body_fail["project_name"]

    # 4. Límite de peso (> 5 MB) bloqueado con HTTP 400 + auditoría
    oversized_pdf = b"%PDF-1.4\n" + (b"0" * (5 * 1024 * 1024 + 512))
    res_huge = client.post(
        "/api/v1/projects/analyze-context",
        headers=headers,
        files={"project_file": ("gigante.pdf", oversized_pdf, "application/pdf")},
    )
    assert res_huge.status_code == 400
    assert "límite de 5 mb" in res_huge.json()["detail"].lower()

    # 5. Límite de ventana LLM recorta caracteres sin romper
    direct_res = asyncio.run(
        analyze_project_context_pdf(
            pdf_bytes,
            "proyecto.pdf",
            content_type="application/pdf",
            max_llm_chars=120,
            openrouter_client=_WorkingLLM(),
        )
    )
    assert direct_res["truncated"] is True
    assert direct_res["text_chars_sent"] == 120
    assert direct_res["mode"] == "llm"

    # 6. Auditor bloqueado por RBAC (403)
    auditor_headers = _login(client, "auditor", "Auditor2026!")
    res_rbac = client.post(
        "/api/v1/projects/analyze-context",
        headers=auditor_headers,
        files={"project_file": ("proyecto.pdf", pdf_bytes, "application/pdf")},
    )
    assert res_rbac.status_code == 403


def test_verdict_audio_script_and_endpoint(tmp_path: Path, monkeypatch) -> None:
    import asyncio
    import httpx
    from app.services.verdict_tts import (
        VerdictTTSError,
        _split_tts_chunks,
        build_verdict_script,
        synthesize_spanish_mp3,
    )

    sample_report_one = {
        "project": {"name": "Dotación Lab 2026"},
        "recommended": {
            "proposal_id": "Prop_A",
            "provider_name": "Grupo Digital Miranda C.A.",
            "tco_usd": 14000.0,
            "tco_ves": 700000.0,
        },
        "comparative_table": [
            {"proposal_id": "Prop_A", "status": "valid", "tco_usd": 14000.0},
            {"proposal_id": "Prop_B", "status": "valid", "tco_usd": 17500.0},
        ],
        "discard_verdicts": [{"proposal_id": "Prop_C", "reasons": ["Socket incompatible"]}],
    }
    script_one = build_verdict_script(sample_report_one)
    assert "Grupo Digital Miranda C.A." in script_one
    assert "Banco Central de Venezuela" in script_one
    assert "neutralizó 1 hallazgo de riesgo o descarte" in script_one
    assert ".00 " not in script_one

    chunks = _split_tts_chunks(script_one, max_chars=180)
    assert len(chunks) >= 2
    assert all(len(c) <= 180 for c in chunks)

    # Verificar síntesis con MockTransport
    fake_mp3 = b"ID3\x03\x00\x00\x00\x00\x00\x00\xff\xfb\x90\x00MOCKMP3"
    transport = httpx.MockTransport(
        lambda request: httpx.Response(200, content=fake_mp3, headers={"content-type": "audio/mpeg"})
    )
    synthesized = asyncio.run(synthesize_spanish_mp3("Prueba de locución corta.", transport=transport))
    assert synthesized == fake_mp3

    # Endpoint REST /reports/{evaluation_id}/verdict-audio
    vault = VaultService(
        master_key=VaultService.generate_master_key_hex(),
        storage_dir=tmp_path / "vault",
    )
    app = create_app(vault=vault, db_path=tmp_path / "app.db")
    client = TestClient(app)
    headers = _login(client, "evaluador", "Evaluador2026!")

    run_res = client.post(
        "/api/v1/evaluations/run",
        headers=headers,
        data={
            "project_name": "Lab Audio Dictamen",
            "location": "Caracas",
            "bcv_rate_usd_ves": "50.00",
            "enable_live_web": "false",
        },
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
    assert run_res.status_code == 202, run_res.text
    eval_id = run_res.json()["evaluation_id"]
    with client.stream("GET", f"/api/v1/evaluations/{eval_id}/stream", headers=headers) as s:
        "".join(s.iter_text())

    async def _fake_tts(text: str, **kwargs) -> bytes:
        assert "Dictamen del Comité" in text
        return fake_mp3

    monkeypatch.setattr("app.api.routes.synthesize_spanish_mp3", _fake_tts)

    auditor_headers = _login(client, "auditor", "Auditor2026!")
    audio_res = client.get(
        f"/api/v1/reports/{eval_id}/verdict-audio",
        headers=auditor_headers,
    )
    assert audio_res.status_code == 200
    assert audio_res.headers["content-type"].startswith("audio/mpeg")
    assert audio_res.content == fake_mp3

    res_404 = client.get("/api/v1/reports/no-existe-123/verdict-audio", headers=headers)
    assert res_404.status_code == 404

    async def _failing_tts(text: str, **kwargs) -> bytes:
        raise VerdictTTSError("Sin salida externa")

    monkeypatch.setattr("app.api.routes.synthesize_spanish_mp3", _failing_tts)
    res_503 = client.get(f"/api/v1/reports/{eval_id}/verdict-audio", headers=headers)
    assert res_503.status_code == 503
