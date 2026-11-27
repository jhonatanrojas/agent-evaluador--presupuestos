"""Pruebas End-to-End reales contra OpenRouter (Gemma 4 + DeepSeek V4.1 + BGE-M3)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import create_app
from app.security.vault import VaultService
from app.services.batch_runner import BatchRunner, validate_salida_payload
from app.services.openrouter_client import OpenRouterClient
from app.services.rag_chat import DocumentRagChat, cosine_similarity

ROOT_DIR = Path(__file__).resolve().parent.parent
PROPUESTAS_DIR = ROOT_DIR / "propuestas"


def _real_openrouter_client() -> OpenRouterClient:
    get_settings.cache_clear()
    client = OpenRouterClient.from_settings(get_settings())
    if not client.is_configured():
        pytest.skip("OPENROUTER_API_KEY real no configurada en entorno/.env")
    return client


@pytest.mark.asyncio
async def test_e2e_openrouter_embeddings_bge_m3() -> None:
    client = _real_openrouter_client()
    assert client.vision_model == "deepseek/deepseek-v4.1-flash"
    assert client.reasoning_model == "deepseek/deepseek-v4.1-flash"
    assert client.embedding_model == "baai/bge-m3"

    vecs = await client.embed_texts(
        [
            "garantía de 24 meses con soporte técnico presencial en Caracas",
            "cobertura técnica postventa y mantenimiento semestral en sitio",
            "receta tradicional de pastel de chocolate con fresas",
        ]
    )
    assert len(vecs) == 3
    assert len(vecs[0]) >= 512
    sim_related = cosine_similarity(vecs[0], vecs[1])
    sim_unrelated = cosine_similarity(vecs[0], vecs[2])
    assert sim_related > sim_unrelated + 0.15


@pytest.mark.asyncio
async def test_e2e_batch_all_10_real_proposals_with_gemma_vision(tmp_path: Path) -> None:
    client = _real_openrouter_client()
    vault = VaultService(
        master_key=VaultService.generate_master_key_hex(),
        storage_dir=tmp_path / "vault",
    )
    runner = BatchRunner(
        vault=vault,
        openrouter_client=client,
        enable_live_web=False,
        use_llm_crosscheck=False,
        max_concurrency=5,
    )
    out_file = tmp_path / "salida.json"
    result = await runner.run_batch(
        lote_dir=ROOT_DIR,
        output_path=out_file,
        repo_dir=ROOT_DIR,
    )

    expected_files = [p.name for p in PROPUESTAS_DIR.iterdir() if p.is_file()]
    assert validate_salida_payload(result.salida, expected_files=expected_files) == []

    print("\n=== RESULTADO REAL E2E (10 PROPUESTAS) ===")
    print(f"Tiempo total lote: {result.duration_seconds:.2f}s")
    for ev in result.evaluations:
        print(
            f"#{ev.rank_position:02d} [{ev.status.upper()}] {ev.proposal_id} | "
            f"TCO=${ev.financial.tco_usd} | Score={ev.technical_score.overall_score:.1f} | "
            f"Motivos={[r.code for r in ev.discard_reasons]}"
        )

    valid_ids = [ev.proposal_id for ev in result.evaluations if ev.status == "valid"]
    discarded_ids = {
        ev.proposal_id for ev in result.evaluations if ev.status == "discarded"
    }

    expected_valid = {
        "Propuesta_602_Krypton_Ingenieria_CA",
        "Propuesta_923_Grupo_Digital_Miranda_CA",
        "Propuesta_841_Avila_Hardware__Redes_CA",
        "Propuesta_638_TecnoAndes_Soluciones_CA",
        "Propuesta_832_Sistemas_del_Valle_CA",
    }
    expected_discarded = {
        "Propuesta_131_ReTech_Outlet_Venezuela_CA",
        "Propuesta_331_Mayorista_Sin_Fronteras_CA",
        "Propuesta_734_Inversiones_Elite_Tech_2026_CA",
        "Propuesta_898_Distribuidora_10x10_Tech_CA",
        "Propuesta_975_Ofertas_Express_Digital_CA",
    }

    assert set(valid_ids) == expected_valid, (
        f"Válidas inesperadas: {set(valid_ids)} vs {expected_valid}"
    )
    assert discarded_ids == expected_discarded
    assert [ev.status for ev in result.evaluations[:5]] == ["valid"] * 5
    assert [ev.status for ev in result.evaluations[5:]] == ["discarded"] * 5
    assert set(valid_ids[:2]) == {
        "Propuesta_602_Krypton_Ingenieria_CA",
        "Propuesta_923_Grupo_Digital_Miranda_CA",
    }

    # También probar Chat RAG real (BGE-M3 + DeepSeek V4.1 Flash) sobre este informe real
    from app.services.evaluation_store import EvaluationManager

    mgr = EvaluationManager(
        vault=vault,
        openrouter_client=client,
    )
    proj = await mgr.create_project("E2E Lab", "La Hoyada, Caracas")
    fake_job = type(
        "Job",
        (),
        {
            "evaluation_id": "e2e",
            "events": [],
            "created_at": "2026-11-27T12:00:00-04:00",
            "finished_at": "2026-11-27T12:00:15-04:00",
            "enable_live_web": False,
        },
    )()
    report = mgr._build_report_payload(proj, fake_job, result.evaluations, result.evaluations[0].financial.bcv_rate_usd_ves)

    rag = DocumentRagChat(openrouter_client=client)
    ans1 = await rag.answer_question(
        "¿Por qué se descartó ReTech Outlet Venezuela y Mayorista Sin Fronteras?",
        report,
    )
    print("\nRAG Descarte:", ans1)
    assert ans1["mode"] == "openrouter_rag"
    assert ans1["embedding_model"] == "baai/bge-m3"
    assert len(ans1["citations"]) >= 1

    ans2 = await rag.answer_question(
        "¿Cuál es la propuesta recomendada #1 y cuál es su TCO real?",
        report,
    )
    print("RAG Recomendada:", ans2)
    assert ans2["mode"] == "openrouter_rag"

    ans3 = await rag.answer_question(
        "¿Cuál es la temperatura promedio en Plutón?",
        report,
    )
    print("RAG Fuera de dominio:", ans3)
    assert "no consta" in ans3["answer"].lower()
    assert ans3["citations"] == []


@pytest.mark.asyncio
async def test_e2e_api_sse_multimodal_real(tmp_path: Path) -> None:
    import httpx

    client_or = _real_openrouter_client()
    vault = VaultService(
        master_key=VaultService.generate_master_key_hex(),
        storage_dir=tmp_path / "vault",
    )
    app = create_app(
        vault=vault,
        openrouter_client=client_or,
        db_path=tmp_path / "app.db",
    )

    mixed_files = [
        ("Propuesta_923_Grupo_Digital_Miranda_CA.pdf", "application/pdf"),
        (
            "Propuesta_638_TecnoAndes_Soluciones_CA.xlsx",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        ),
        ("Propuesta_832_Sistemas_del_Valle_CA.jpg", "image/jpeg"),
        ("Propuesta_602_Krypton_Ingenieria_CA.png", "image/png"),
        ("Propuesta_131_ReTech_Outlet_Venezuela_CA.pdf", "application/pdf"),
        ("Propuesta_975_Ofertas_Express_Digital_CA.jpg", "image/jpeg"),
    ]
    files_payload = [
        ("project_file", ("proyecto.pdf", (ROOT_DIR / "proyecto.pdf").read_bytes(), "application/pdf")),
        *[
            ("proposals", (name, (PROPUESTAS_DIR / name).read_bytes(), mime))
            for name, mime in mixed_files
        ],
    ]

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(
        transport=transport, base_url="http://testserver", timeout=60.0
    ) as client:
        login_res = await client.post(
            "/api/v1/auth/login",
            json={"username": "evaluador", "password": "Evaluador2026!"},
        )
        assert login_res.status_code == 200, login_res.text
        headers = {"Authorization": f"Bearer {login_res.json()['access_token']}"}

        run_res = await client.post(
            "/api/v1/evaluations/run",
            headers=headers,
            data={
                "project_name": "E2E Multimodal Mixto",
                "location": "La Hoyada, Caracas",
                "bcv_rate_usd_ves": "50.00",
            },
            files=files_payload,
        )
        assert run_res.status_code == 202, run_res.text
        eval_id = run_res.json()["evaluation_id"]

        async with client.stream(
            "GET", f"/api/v1/evaluations/{eval_id}/stream", headers=headers
        ) as stream_resp:
            assert stream_resp.status_code == 200
            chunks = [chunk async for chunk in stream_resp.aiter_text()]
            raw_sse = "".join(chunks)
        assert "event: complete" in raw_sse

        rep = (await client.get(f"/api/v1/reports/{eval_id}", headers=headers)).json()
        assert rep["summary"]["total"] == 6
        assert rep["summary"]["valid_count"] == 4
        assert rep["summary"]["discarded_count"] == 2
        assert set(v["proposal_id"] for v in rep["discard_verdicts"]) == {
            "Propuesta_131_ReTech_Outlet_Venezuela_CA",
            "Propuesta_975_Ofertas_Express_Digital_CA",
        }
        assert (
            await client.get(f"/api/v1/reports/{eval_id}/xlsx", headers=headers)
        ).status_code == 200
