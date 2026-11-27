"""Pruebas del Grafo Agéntico nativo (AgentStateGraph), re-OCR condicional, Tool Calling y SSE."""

from __future__ import annotations

import asyncio
import io
import json
from pathlib import Path
from typing import Any

import httpx
import pymupdf as fitz
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.main import create_app
from app.security.vault import VaultService
from app.services.agent_graph import (
    AGENT_TOOL_SCHEMAS,
    END,
    AgentStateGraph,
    ProposalAgentOrchestrator,
)
from app.services.deterministic_auditor import DeterministicAuditor
from app.services.financial import FinancialNormalizer
from app.services.ingestor import MultimodalIngestor
from app.services.market_search import MarketPriceResearcher
from app.services.openrouter_client import OpenRouterClient
from app.services.ranker import ProposalRanker

ROOT_DIR = Path(__file__).resolve().parent.parent
PROPUESTAS_DIR = ROOT_DIR / "propuestas"


def _make_sample_png() -> bytes:
    img = Image.new("RGB", (120, 60), color=(245, 248, 252))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _make_scanned_pdf() -> bytes:
    doc = fitz.open()
    page = doc.new_page(width=200, height=120)
    page.draw_rect(fitz.Rect(10, 10, 190, 110), color=(0, 0, 0), width=1.5)
    raw = doc.tobytes()
    doc.close()
    return raw


def _valid_vision_payload(*, unit_price: float, declared_total: float, sub: float) -> dict[str, Any]:
    return {
        "transcription": f"Proveedor OCR Test C.A. | 10 Estaciones x {unit_price} = {sub} | 1 Docente x 1800 = 1800 | Total {declared_total}",
        "provider_name": "Proveedor OCR Test C.A.",
        "provider_rif": "J-12345678-9",
        "provider_city": "Caracas",
        "currency": "USD",
        "declared_total": declared_total,
        "warranty": "24 meses en sitio",
        "payment_terms": "Transferencia USD/Bs BCV",
        "notes": "Incluye traslado e instalación en Caracas.",
        "peripherals": {
            "has_monitor": True,
            "has_keyboard": True,
            "has_mouse": True,
            "has_electrical_protection": True,
            "summary": "Monitor 24 IPS, teclado, mouse, UPS 1500VA",
        },
        "line_items": [
            {
                "item_name": "Estación Estudiantes Ryzen 5 7600 RTX 4060 32GB B650M DDR5",
                "specification": "Ryzen 5 7600 AM5 B650M DDR5 32GB 1TB NVMe RTX 4060 PSU 650W Monitor IPS teclado mouse",
                "quantity": 10,
                "unit_price": unit_price,
                "declared_subtotal": sub,
                "currency": "USD",
            },
            {
                "item_name": "Estación Docente Ryzen 7 7700 RTX 4070 64GB UPS 1500VA",
                "specification": "Ryzen 7 7700 AM5 B650 DDR5 64GB 2TB NVMe RTX 4070 PSU 750W UPS Onda Pura",
                "quantity": 1,
                "unit_price": 1800,
                "declared_subtotal": 1800,
                "currency": "USD",
            },
        ],
    }


def _login(client: TestClient, username: str, password: str) -> dict[str, str]:
    res = client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": password},
    )
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_agent_state_graph_engine_conditional_and_step_limit() -> None:
    graph = AgentStateGraph()
    visited: list[str] = []

    class _S:
        def __init__(self) -> None:
            self.n = 0
            self.transitions: list[dict[str, Any]] = []

    def _start(s: _S) -> None:
        visited.append("start")

    def _loop(s: _S) -> None:
        s.n += 1
        visited.append(f"loop_{s.n}")

    graph.add_node("start", _start)
    graph.add_node("loop", _loop)
    graph.set_entry_point("start")
    graph.add_edge("start", "loop")
    graph.add_conditional_edges(
        "loop",
        lambda s: ("loop", "reintento") if s.n < 2 else (END, "listo"),
    )

    state = _S()
    asyncio.run(graph.ainvoke(state, max_steps=10))
    assert visited == ["start", "loop_1", "loop_2"]
    assert [t["to"] for t in state.transitions] == ["loop", "loop", END]

    with pytest.raises(RuntimeError):
        asyncio.run(graph.ainvoke(_S(), max_steps=1))


def test_ocr_reverification_edge_max_retries_1_png_and_scanned_pdf(tmp_path: Path) -> None:
    vault = VaultService(
        master_key=VaultService.generate_master_key_hex(),
        storage_dir=tmp_path / "vault",
    )

    # Caso A: PNG con falsa discrepancia OCR rescatada al segundo intento (10 * 1290 != 12000 -> corrige a 12900)
    png_vision_calls = 0

    def _png_handler(request: httpx.Request) -> httpx.Response:
        nonlocal png_vision_calls
        png_vision_calls += 1
        if png_vision_calls == 1:
            payload = _valid_vision_payload(unit_price=1200, declared_total=14700, sub=12000)
            # Primera lectura confundió unit_price 1290 -> 1200 y sub 12900 -> 12000, pero total era 14700 (descuadre $900)
        else:
            payload = {
                "line_items": _valid_vision_payload(unit_price=1290, declared_total=14700, sub=12900)["line_items"],
                "declared_total": 14700,
            }
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": json.dumps(payload)}}]},
        )

    client_a = OpenRouterClient(
        api_key="sk-or-v1-test-key",
        transport=httpx.MockTransport(_png_handler),
    )
    orch_a = ProposalAgentOrchestrator(
        ingestor=MultimodalIngestor(vault=vault, openrouter_client=client_a),
        auditor=DeterministicAuditor(openrouter_client=client_a),
        market_researcher=MarketPriceResearcher(vault=vault, enable_live_web=False),
        financial_normalizer=FinancialNormalizer(),
        ranker=ProposalRanker(),
        openrouter_client=client_a,
    )
    events_a: list[dict[str, Any]] = []
    orch_a.event_callback = lambda **kw: events_a.append(kw)

    state_a = asyncio.run(
        orch_a.run_proposal(
            raw_bytes=_make_sample_png(),
            filename="Propuesta_Img_Rescatada.png",
            enable_llm_tool_loop=False,
        )
    )
    assert png_vision_calls == 2
    assert state_a.ocr_retries == 1
    assert state_a.ocr_reverification_improved is True
    assert state_a.evaluation is not None
    assert state_a.evaluation.arithmetic.passed is True
    assert state_a.evaluation.status == "valid"
    assert any(tr["from"] == "verify_arithmetic" and tr["to"] == "ocr_reverify" for tr in state_a.transitions)

    # Caso B: PDF escaneado donde el error aritmético PERSISTE -> máx 1 reintento, confirma descarte
    pdf_vision_calls = 0

    def _pdf_handler(request: httpx.Request) -> httpx.Response:
        nonlocal pdf_vision_calls
        pdf_vision_calls += 1
        # Error real: 10 * 1200 = 12000 != 13500
        payload = _valid_vision_payload(unit_price=1200, declared_total=15300, sub=13500)
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": json.dumps(payload)}}]},
        )

    client_b = OpenRouterClient(
        api_key="sk-or-v1-test-key",
        transport=httpx.MockTransport(_pdf_handler),
    )
    orch_b = ProposalAgentOrchestrator(
        ingestor=MultimodalIngestor(vault=vault, openrouter_client=client_b),
        auditor=DeterministicAuditor(openrouter_client=client_b),
        market_researcher=MarketPriceResearcher(vault=vault, enable_live_web=False),
        financial_normalizer=FinancialNormalizer(),
        ranker=ProposalRanker(),
        openrouter_client=client_b,
    )
    state_b = asyncio.run(
        orch_b.run_proposal(
            raw_bytes=_make_scanned_pdf(),
            filename="Propuesta_PDF_Escaneado.pdf",
            enable_llm_tool_loop=False,
        )
    )
    assert pdf_vision_calls == 2
    assert state_b.ocr_retries == 1
    assert state_b.ocr_reverification_improved is False
    assert state_b.evaluation is not None
    assert state_b.evaluation.arithmetic.passed is False
    assert any(r.code == "arithmetic_error" for r in state_b.evaluation.discard_reasons)


def test_agent_tool_calling_loop_bounded_and_fallback(tmp_path: Path) -> None:
    vault = VaultService(
        master_key=VaultService.generate_master_key_hex(),
        storage_dir=tmp_path / "vault",
    )
    prop_pdf = (PROPUESTAS_DIR / "Propuesta_923_Grupo_Digital_Miranda_CA.pdf").read_bytes()

    # 1. Loop multi-turno real con tool_calls -> role="tool" -> veredicto estructurado
    captured_payloads: list[dict[str, Any]] = []

    def _tool_loop_handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        captured_payloads.append(body)
        turn = len(captured_payloads)
        if turn == 1:
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "message": {
                                "role": "assistant",
                                "content": "",
                                "tool_calls": [
                                    {
                                        "id": "tc_1",
                                        "type": "function",
                                        "function": {
                                            "name": "verify_hardware_and_power",
                                            "arguments": "{}",
                                        },
                                    },
                                    {
                                        "id": "tc_2",
                                        "type": "function",
                                        "function": {
                                            "name": "calculate_real_tco_bcv",
                                            "arguments": "{\"check_surcharges\": true}",
                                        },
                                    },
                                ],
                            }
                        }
                    ]
                },
            )
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "content": json.dumps(
                                {
                                    "reasoning": "Hardware AM5/DDR5 compatible y recargo TCO BCV calculado.",
                                    "issues": [],
                                }
                            ),
                        }
                    }
                ]
            },
        )

    llm_ok = OpenRouterClient(
        api_key="sk-or-v1-test-key",
        transport=httpx.MockTransport(_tool_loop_handler),
    )
    orch = ProposalAgentOrchestrator(
        ingestor=MultimodalIngestor(vault=vault, openrouter_client=llm_ok),
        auditor=DeterministicAuditor(openrouter_client=llm_ok),
        market_researcher=MarketPriceResearcher(vault=vault, enable_live_web=False),
        financial_normalizer=FinancialNormalizer(),
        ranker=ProposalRanker(),
        openrouter_client=llm_ok,
    )
    events: list[dict[str, Any]] = []
    orch.event_callback = lambda **kw: events.append(kw)

    state = asyncio.run(
        orch.run_proposal(
            raw_bytes=prop_pdf,
            filename="Propuesta_923_Grupo_Digital_Miranda_CA.pdf",
            enable_llm_tool_loop=True,
        )
    )
    assert len(captured_payloads) == 2
    assert captured_payloads[0]["tool_choice"] == "auto"
    sent_tool_names = [t["function"]["name"] for t in captured_payloads[0]["tools"]]
    assert sent_tool_names == [
        "verify_arithmetic_decimal",
        "verify_hardware_and_power",
        "search_web_market_prices",
        "calculate_real_tco_bcv",
    ]
    assert len(AGENT_TOOL_SCHEMAS) == 4
    tool_msgs = [m for m in captured_payloads[1]["messages"] if m.get("role") == "tool"]
    assert {m["name"] for m in tool_msgs} == {"verify_hardware_and_power", "calculate_real_tco_bcv"}
    assert state.llm_tool_calls_count == 2
    assert state.tool_iterations == 2
    assert state.agent_reasoning.startswith("Hardware AM5")
    # Las 4 herramientas quedaron ejecutadas (incluyendo fallback de search_web_market_prices)
    assert state.executed_tools == set(sent_tool_names)
    assert any(
        e["stage"] == "tool_call" and "🔧 Tool Call ->" in e["message"]
        for e in events
    )

    # 2. Tope estricto max_iterations = 3 si el modelo insiste en tool_calls infinitos
    infinite_calls = 0

    def _infinite_tool_handler(request: httpx.Request) -> httpx.Response:
        nonlocal infinite_calls
        infinite_calls += 1
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "content": "",
                            "tool_calls": [
                                {
                                    "id": f"tc_inf_{infinite_calls}",
                                    "type": "function",
                                    "function": {
                                        "name": "verify_arithmetic_decimal",
                                        "arguments": "{}",
                                    },
                                }
                            ],
                        }
                    }
                ]
            },
        )

    llm_inf = OpenRouterClient(
        api_key="sk-or-v1-test-key",
        max_retries=1,
        transport=httpx.MockTransport(_infinite_tool_handler),
    )
    orch_inf = ProposalAgentOrchestrator(
        ingestor=MultimodalIngestor(vault=vault, openrouter_client=llm_inf),
        auditor=DeterministicAuditor(openrouter_client=llm_inf),
        market_researcher=MarketPriceResearcher(vault=vault, enable_live_web=False),
        financial_normalizer=FinancialNormalizer(),
        ranker=ProposalRanker(),
        openrouter_client=llm_inf,
    )
    state_inf = asyncio.run(
        orch_inf.run_proposal(
            raw_bytes=prop_pdf,
            filename="Propuesta_923_Grupo_Digital_Miranda_CA.pdf",
            enable_llm_tool_loop=True,
        )
    )
    assert infinite_calls == 3
    assert state_inf.tool_iterations == 3
    assert state_inf.evaluation is not None
    assert state_inf.executed_tools == set(sent_tool_names)

    # 3. Fallo HTTP 500 del modelo -> fallback determinista limpio sin romper
    llm_err = OpenRouterClient(
        api_key="sk-or-v1-test-key",
        max_retries=1,
        transport=httpx.MockTransport(lambda req: httpx.Response(500, text="boom")),
    )
    orch_err = ProposalAgentOrchestrator(
        ingestor=MultimodalIngestor(vault=vault, openrouter_client=llm_err),
        auditor=DeterministicAuditor(openrouter_client=llm_err),
        market_researcher=MarketPriceResearcher(vault=vault, enable_live_web=False),
        financial_normalizer=FinancialNormalizer(),
        ranker=ProposalRanker(),
        openrouter_client=llm_err,
    )
    state_err = asyncio.run(
        orch_err.run_proposal(
            raw_bytes=prop_pdf,
            filename="Propuesta_923_Grupo_Digital_Miranda_CA.pdf",
            enable_llm_tool_loop=True,
        )
    )
    assert state_err.evaluation is not None
    assert state_err.evaluation.status == "valid"
    assert state_err.executed_tools == set(sent_tool_names)


def test_sse_stream_emits_graph_transitions_and_tool_calls(tmp_path: Path) -> None:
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
            "project_name": "Lab Grafo Agéntico SSE",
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

    with client.stream("GET", f"/api/v1/evaluations/{eval_id}/stream", headers=headers) as stream:
        raw_sse = "".join(stream.iter_text())

    assert "Grafo [ingest_and_shield → verify_arithmetic]" in raw_sse
    assert "Grafo [verify_arithmetic → agent_tool_reasoning]" in raw_sse
    assert "Grafo [synthesize_verdict → __END__]" in raw_sse
    assert "🔧 Tool Call -> verify_arithmetic_decimal" in raw_sse
    assert "🔧 Tool Call -> verify_hardware_and_power" in raw_sse
    assert "🔧 Tool Call -> search_web_market_prices" in raw_sse
    assert "🔧 Tool Call -> calculate_real_tco_bcv" in raw_sse

    rep_res = client.get(f"/api/v1/reports/{eval_id}", headers=headers)
    assert rep_res.status_code == 200
    rows = rep_res.json()["comparative_table"]
    assert all(len(r.get("agent_graph", {}).get("transitions", [])) >= 4 for r in rows)
    assert all(len(r.get("agent_graph", {}).get("tool_calls", [])) >= 4 for r in rows)
