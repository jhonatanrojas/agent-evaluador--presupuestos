"""Grafo de Estados Agéntico Ligero (AgentStateGraph) nativo en Python con Tool Calling acotado."""

from __future__ import annotations

import asyncio
import inspect
import json
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Callable

from app.models.audit import (
    ArithmeticCheckResult,
    AuditIssue,
    FinancialBreakdown,
    HardwareCompatibilityResult,
    MarketPriceReference,
    PowerCapacityResult,
    ProposalEvaluation,
)
from app.models.proposal import IngestedProposal, ProjectRequirement
from app.services.deterministic_auditor import DeterministicAuditor, _full_proposal_text
from app.services.financial import FinancialNormalizer
from app.services.ingestor import MultimodalIngestor
from app.services.market_search import MarketPriceResearcher
from app.services.openrouter_client import OpenRouterClient, parse_json_content
from app.services.ranker import ProposalRanker

END = "__END__"

_ALLOWED_LLM_ISSUE_CODES = {
    "hardware_incompatibility",
    "abusive_cost_or_terms",
    "obsolete_or_refurbished",
}


@dataclass(frozen=True)
class GraphTransition:
    """Registro inmutable de cada transición entre nodos del grafo agéntico."""

    step: int
    from_node: str
    to_node: str
    reason: str = ""


class AgentStateGraph:
    """Motor ligero de grafo de estados dirigido con aristas condicionales acotadas."""

    def __init__(self) -> None:
        self._nodes: dict[str, Callable[[Any], Any]] = {}
        self._edges: dict[str, str] = {}
        self._routers: dict[str, Callable[[Any], str | tuple[str, str]]] = {}
        self._entry_point: str | None = None

    def add_node(self, name: str, fn: Callable[[Any], Any]) -> None:
        self._nodes[name] = fn

    def set_entry_point(self, name: str) -> None:
        self._entry_point = name

    def add_edge(self, source: str, target: str) -> None:
        self._edges[source] = target

    def add_conditional_edges(
        self,
        source: str,
        router: Callable[[Any], str | tuple[str, str]],
    ) -> None:
        self._routers[source] = router

    async def ainvoke(
        self,
        state: Any,
        *,
        max_steps: int = 16,
        on_transition: Callable[[GraphTransition], None] | None = None,
    ) -> Any:
        if not self._entry_point or self._entry_point not in self._nodes:
            raise ValueError("El grafo no tiene punto de entrada válido.")

        current = self._entry_point
        steps = 0

        while current != END:
            if steps >= max_steps:
                raise RuntimeError(
                    f"El grafo superó el límite de seguridad de {max_steps} pasos en '{current}'."
                )
            node_fn = self._nodes[current]
            res = node_fn(state)
            if inspect.isawaitable(res):
                await res

            steps += 1
            reason = "arista directa"
            if current in self._routers:
                routed = self._routers[current](state)
                if isinstance(routed, tuple):
                    next_node, reason = routed
                else:
                    next_node, reason = routed, "arista condicional"
            elif current in self._edges:
                next_node = self._edges[current]
            else:
                next_node = END
                reason = "sin arista saliente"

            transition = GraphTransition(
                step=steps,
                from_node=current,
                to_node=next_node,
                reason=reason,
            )
            if hasattr(state, "transitions") and isinstance(state.transitions, list):
                state.transitions.append(
                    {
                        "step": transition.step,
                        "from": transition.from_node,
                        "to": transition.to_node,
                        "reason": transition.reason,
                    }
                )
            if on_transition is not None:
                on_transition(transition)

            if next_node != END and next_node not in self._nodes:
                raise KeyError(f"Nodo destino desconocido en el grafo: '{next_node}'.")
            current = next_node

        return state


AGENT_TOOL_SCHEMAS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "verify_arithmetic_decimal",
            "description": (
                "Ejecuta verificación aritmética exacta en Python (Decimal) sobre cantidades, "
                "precios unitarios, subtotales e IVA 16% de la cotización."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "reason": {
                        "type": "string",
                        "description": "Motivo breve de la verificación aritmética.",
                    }
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "verify_hardware_and_power",
            "description": (
                "Valida determinísticamente compatibilidad técnica/normativa y capacidad operativa o energética "
                "según el rubro del proyecto (TI, salud, energía eléctrica, HVAC, obras o servicios)."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "focus": {
                        "type": "string",
                        "description": "Aspecto técnico o normativo a inspeccionar.",
                    }
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_web_market_prices",
            "description": (
                "Consulta referencias de precios de mercado para los componentes clave "
                "y detecta posibles sobreprecios respecto al estándar."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "focus_component": {
                        "type": "string",
                        "description": "Componente o estación principal a contrastar.",
                    }
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "calculate_real_tco_bcv",
            "description": (
                "Normaliza montos a USD/Bolívares según la tasa oficial BCV vigente e "
                "incorpora fletes, instalación y recargos ocultos en el TCO real."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "check_surcharges": {
                        "type": "boolean",
                        "description": "Indica si debe desglosar recargos y letra pequeña.",
                    }
                },
                "required": [],
            },
        },
    },
]


@dataclass
class ProposalAgentState:
    """Estado compartido a través de los nodos y bucles del grafo agéntico."""

    raw_bytes: bytes | None = None
    filename: str = ""
    proposal: IngestedProposal | None = None
    project: ProjectRequirement | None = None
    project_location: str = "Caracas"
    bcv_rate: Decimal | None = None
    enable_llm_tool_loop: bool = False

    max_ocr_retries: int = 1
    ocr_retries: int = 0
    ocr_reverification_improved: bool = False

    max_tool_iterations: int = 3
    tool_iterations: int = 0
    llm_tool_calls_count: int = 0

    arithmetic: ArithmeticCheckResult | None = None
    hardware: HardwareCompatibilityResult | None = None
    power: PowerCapacityResult | None = None
    market_refs: list[MarketPriceReference] | None = None
    financial: FinancialBreakdown | None = None

    llm_issues: list[AuditIssue] = field(default_factory=list)
    agent_reasoning: str = ""
    evaluation: ProposalEvaluation | None = None

    transitions: list[dict[str, Any]] = field(default_factory=list)
    tool_calls_log: list[dict[str, Any]] = field(default_factory=list)
    executed_tools: set[str] = field(default_factory=set)


_TOOL_AGENT_SYSTEM_PROMPT = (
    "Eres un agente auditor técnico-financiero multisectorial autónomo de SIAE para compras públicas del Estado "
    "(TI, Salud/Hospitales, Energía Eléctrica, Climatización HVAC, Obras e Infraestructura, Transporte, Agroindustria y Servicios). "
    "Dispones de herramientas deterministas exactas (Python Decimal, reglas técnicas/normativas y de capacidad operativa/energética, "
    "referencias de mercado y normalizador financiero TCO BCV). "
    "Si necesitas inspeccionar compatibilidad técnica, precios de mercado o recargos ocultos TCO BCV, "
    "invoca las herramientas disponibles mediante tool_calls.\n"
    "REGLAS ESTRICTAS ANTI-FALSOS-POSITIVOS:\n"
    "- NO reportes en 'issues' notas comerciales estándar de pago en bolívares a tasa BCV (ej. '+4% gestión cambiaria'), "
    "esquemas de anticipo/entrega (50/50, 40/60) ni ítems o software libre cotizados en $0 por estar embebidos en el suministro.\n"
    "- NO apliques requisitos de computadoras/GPU dedicada cuando el proyecto sea de otro rubro (salud, energía, climatización, obras, servicios).\n"
    "- NO reportes sobreprecio si search_web_market_prices devuelve flagged_overprice=false.\n"
    "- Reporta en 'issues' ÚNICAMENTE defectos reales comprobables con cita textual: incompatibilidad física/eléctrica/normativa, "
    "capacidad operativa insuficiente, equipos/insumos obsoletos, vencidos o usados/reacondicionados, software trial que pasa a cobrarse, "
    "garantía válida solo en el exterior o recargos de flete >= 35%.\n"
    "Cuando tengas evidencia suficiente, responde únicamente con un JSON válido con el formato:\n"
    '{"reasoning": "síntesis breve de recargos/compatibilidad", '
    '"issues": [{"code": "hardware_incompatibility|abusive_cost_or_terms|obsolete_or_refurbished", '
    '"title": "...", "detail": "...", "evidence": "cita textual exacta de la propuesta"}]}'
)


class ProposalAgentOrchestrator:
    """Orquestador basado en AgentStateGraph para evaluar cada propuesta."""

    def __init__(
        self,
        *,
        ingestor: MultimodalIngestor,
        auditor: DeterministicAuditor,
        market_researcher: MarketPriceResearcher,
        financial_normalizer: FinancialNormalizer,
        ranker: ProposalRanker,
        openrouter_client: OpenRouterClient | None = None,
        event_callback: Callable[..., None] | None = None,
    ) -> None:
        self.ingestor = ingestor
        self.auditor = auditor
        self.market_researcher = market_researcher
        self.financial_normalizer = financial_normalizer
        self.ranker = ranker
        self.openrouter_client = openrouter_client
        self.event_callback = event_callback
        self.graph = self._build_graph()

    def _emit(
        self,
        *,
        stage: str,
        message: str,
        level: str = "info",
        proposal_id: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        if self.event_callback is not None:
            self.event_callback(
                stage=stage,
                message=message,
                level=level,
                proposal_id=proposal_id,
                details=details or {},
            )

    def _build_graph(self) -> AgentStateGraph:
        graph = AgentStateGraph()
        graph.add_node("ingest_and_shield", self._node_ingest_and_shield)
        graph.add_node("verify_arithmetic", self._node_verify_arithmetic)
        graph.add_node("ocr_reverify", self._node_ocr_reverify)
        graph.add_node("agent_tool_reasoning", self._node_agent_tool_reasoning)
        graph.add_node("synthesize_verdict", self._node_synthesize_verdict)

        graph.set_entry_point("ingest_and_shield")
        graph.add_edge("ingest_and_shield", "verify_arithmetic")
        graph.add_conditional_edges("verify_arithmetic", self._route_after_arithmetic)
        graph.add_edge("ocr_reverify", "verify_arithmetic")
        graph.add_edge("agent_tool_reasoning", "synthesize_verdict")
        graph.add_edge("synthesize_verdict", END)
        return graph

    async def _node_ingest_and_shield(self, state: ProposalAgentState) -> None:
        if state.proposal is None:
            if state.raw_bytes is None or not state.filename:
                raise ValueError("Se requiere proposal o (raw_bytes + filename).")
            state.proposal = await self.ingestor.ingest_proposal(
                state.raw_bytes,
                filename=state.filename,
                skip_inline_recheck=True,
            )

        prop = state.proposal
        self._emit(
            stage="ingest",
            proposal_id=prop.proposal_id,
            message=(
                f"Extracción multimodal ({prop.source_format.upper()}) de '{prop.filename}': "
                f"{len(prop.line_items)} ítem(s) extraídos."
            ),
        )
        if prop.injection_report.auto_discard:
            self._emit(
                stage="shield",
                level="alert",
                proposal_id=prop.proposal_id,
                message=(
                    f"ALERTA Prompt Injection neutralizada en '{prop.filename}': "
                    "propuesta marcada para descarte automático."
                ),
            )
        else:
            self._emit(
                stage="shield",
                level="success",
                proposal_id=prop.proposal_id,
                message=f"Escudo Anti-Injection verificado sin anomalías en '{prop.filename}'.",
            )

    async def _exec_tool(
        self,
        state: ProposalAgentState,
        tool_name: str,
        *,
        source: str,
        force: bool = False,
    ) -> dict[str, Any]:
        assert state.proposal is not None
        prop = state.proposal

        if tool_name == "verify_arithmetic_decimal":
            if force or state.arithmetic is None:
                state.arithmetic = self.auditor.check_arithmetic(prop)
            arith = state.arithmetic
            result = {
                "passed": arith.passed,
                "sum_of_subtotals": float(arith.sum_of_subtotals),
                "declared_total": (
                    float(arith.declared_total) if arith.declared_total is not None else None
                ),
                "difference": float(arith.difference),
                "line_errors": list(arith.line_errors),
            }
            summary_msg = (
                f"OK (${arith.sum_of_subtotals:,.2f})"
                if arith.passed
                else f"Discrepancia ${arith.difference:,.2f} ({len(arith.line_errors)} línea(s))"
            )
        elif tool_name == "verify_hardware_and_power":
            if force or state.hardware is None:
                state.hardware = self.auditor.check_hardware_compatibility(
                    prop, project=state.project
                )
            if force or state.power is None:
                state.power = self.auditor.check_power_capacity(
                    prop, project=state.project
                )
            hw, pwr = state.hardware, state.power
            result = {
                "hardware_passed": hw.passed,
                "hardware_issues": list(hw.issues),
                "power_passed": pwr.passed,
                "power_issues": list(pwr.issues),
                "protection_type": pwr.protection_type,
            }
            summary_msg = (
                f"Compatibilidad/Capacidad OK ({pwr.protection_type})"
                if (hw.passed and pwr.passed)
                else f"Incidencias Compatibilidad={len(hw.issues)} Capacidad={len(pwr.issues)}"
            )
        elif tool_name == "search_web_market_prices":
            if force or state.market_refs is None:
                state.market_refs = await self.market_researcher.research_proposal(
                    prop, bcv_rate_usd_ves=state.bcv_rate
                )
            refs = state.market_refs
            flagged = [m.component_label for m in refs if m.flagged_overprice]
            result = {
                "references_count": len(refs),
                "overpriced_components": flagged,
                "references": [
                    {
                        "component": m.component_label,
                        "proposed_usd": float(m.proposed_unit_price_usd),
                        "market_ref_usd": (
                            float(m.market_reference_usd)
                            if m.market_reference_usd is not None
                            else None
                        ),
                        "min_usd": float(m.min_usd) if m.min_usd is not None else None,
                        "max_usd": float(m.max_usd) if m.max_usd is not None else None,
                        "brecha_pct": float(m.brecha_pct) if m.brecha_pct is not None else None,
                        "source_mode": m.source_mode,
                        "from_cache": m.from_cache,
                        "sources": m.sources[:3],
                        "flagged_overprice": m.flagged_overprice,
                    }
                    for m in refs
                ],
            }
            summary_msg = (
                f"{len(refs)} referencia(s); alertas={len(flagged)}"
            )
        elif tool_name == "calculate_real_tco_bcv":
            if force or state.financial is None:
                state.financial = self.financial_normalizer.normalize_proposal(
                    prop,
                    project_location=state.project_location,
                    bcv_rate_usd_ves=state.bcv_rate,
                )
            fin = state.financial
            result = {
                "declared_total_usd": float(fin.declared_total_usd),
                "validated_subtotal_usd": float(fin.validated_subtotal_usd),
                "shipping_freight_usd": float(fin.shipping_freight_usd),
                "installation_usd": float(fin.installation_usd),
                "hidden_surcharges_usd": float(fin.hidden_surcharges_usd),
                "tco_usd": float(fin.tco_usd),
                "tco_ves": float(fin.tco_ves),
                "bcv_rate_usd_ves": float(fin.bcv_rate_usd_ves),
            }
            summary_msg = (
                f"TCO ${fin.tco_usd:,.2f} USD / Bs. {fin.tco_ves:,.2f}"
            )
        else:
            return {"error": f"Herramienta desconocida: {tool_name}"}

        state.executed_tools.add(tool_name)
        state.tool_calls_log.append(
            {
                "tool": tool_name,
                "source": source,
                "summary": summary_msg,
            }
        )
        self._emit(
            stage="tool_call",
            level="info",
            proposal_id=prop.proposal_id,
            message=f"🔧 Tool Call -> {tool_name}({prop.proposal_id}) [{source}]: {summary_msg}",
            details={"tool": tool_name, "source": source},
        )
        return result

    async def _node_verify_arithmetic(self, state: ProposalAgentState) -> None:
        await self._exec_tool(
            state,
            "verify_arithmetic_decimal",
            source="graph_deterministic",
            force=True,
        )

    def _route_after_arithmetic(self, state: ProposalAgentState) -> tuple[str, str]:
        assert state.proposal is not None
        assert state.arithmetic is not None
        prop = state.proposal
        is_visual_doc = prop.source_format in ("jpg", "png") or (
            prop.source_format == "pdf" and prop.vision_status == "completed"
        )
        can_retry_ocr = (
            not state.arithmetic.passed
            and state.ocr_retries < state.max_ocr_retries
            and is_visual_doc
            and state.raw_bytes is not None
            and self.openrouter_client is not None
            and self.openrouter_client.is_configured()
        )
        if can_retry_ocr:
            return (
                "ocr_reverify",
                f"Discrepancia numérica en {prop.source_format.upper()}; activando re-verificación OCR (1/{state.max_ocr_retries})",
            )
        return (
            "agent_tool_reasoning",
            "Aritmética validada"
            if state.arithmetic.passed
            else "Continuando hacia auditoría integral y razonamiento de herramientas",
        )

    async def _node_ocr_reverify(self, state: ProposalAgentState) -> None:
        assert state.proposal is not None
        assert state.arithmetic is not None
        assert state.raw_bytes is not None

        prop = state.proposal
        state.ocr_retries += 1
        self._emit(
            stage="ocr_reverify",
            level="warning",
            proposal_id=prop.proposal_id,
            message=(
                f"Re-verificación focalizada OCR/Manuscrito ({state.ocr_retries}/{state.max_ocr_retries}) "
                f"en '{prop.filename}' ante discrepancia de ${state.arithmetic.difference:,.2f}."
            ),
        )
        line_hints = list(state.arithmetic.line_errors)
        if not line_hints and state.arithmetic.difference > Decimal("0.02"):
            line_hints = [
                f"Suma subtotales (${state.arithmetic.sum_of_subtotals}) != Total declarado (${state.arithmetic.declared_total})"
            ]
        updated_prop, improved = await self.ingestor.reverify_visual_arithmetic(
            prop,
            raw_bytes=state.raw_bytes,
            line_errors=line_hints,
            declared_total=state.arithmetic.declared_total,
        )
        state.proposal = updated_prop
        state.ocr_reverification_improved = improved
        self._emit(
            stage="ocr_reverify",
            level="success" if improved else "warning",
            proposal_id=prop.proposal_id,
            message=(
                f"Re-lectura visual corrigió dígitos de la tabla en '{prop.filename}'."
                if improved
                else f"Re-lectura visual confirmó las cifras originales en '{prop.filename}'."
            ),
        )

    async def _run_llm_tool_loop(self, state: ProposalAgentState) -> None:
        assert state.proposal is not None
        if not (
            state.enable_llm_tool_loop
            and self.openrouter_client is not None
            and self.openrouter_client.is_configured()
        ):
            return

        prop = state.proposal
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": _TOOL_AGENT_SYSTEM_PROMPT},
            {
                "role": "user",
                "content": (
                    f"Propuesta: {prop.proposal_id} ({prop.provider_name or prop.filename})\n"
                    f"Aritmética inicial: passed={state.arithmetic.passed if state.arithmetic else None}, "
                    f"diff=${state.arithmetic.difference if state.arithmetic else 0}\n"
                    f"Texto sanitizado:\n{_full_proposal_text(prop)[:4500]}"
                ),
            },
        ]

        for iteration in range(1, state.max_tool_iterations + 1):
            state.tool_iterations = iteration
            try:
                assistant_msg = await asyncio.wait_for(
                    self.openrouter_client.chat_with_tools(
                        messages=messages,
                        tools=AGENT_TOOL_SCHEMAS,
                        tool_choice="auto",
                        temperature=0.0,
                    ),
                    timeout=15.0,
                )
            except Exception as exc:
                self._emit(
                    stage="graph",
                    level="warning",
                    proposal_id=prop.proposal_id,
                    message=f"Loop agéntico OpenRouter en fallback determinista ({type(exc).__name__}).",
                )
                return

            tool_calls = assistant_msg.get("tool_calls") or []
            if not tool_calls:
                raw_content = str(assistant_msg.get("content") or "").strip()
                if raw_content:
                    try:
                        parsed = parse_json_content(raw_content)
                        state.agent_reasoning = str(parsed.get("reasoning") or "").strip()[:500]
                        for entry in parsed.get("issues", []) or []:
                            if not isinstance(entry, dict):
                                continue
                            code = str(entry.get("code", ""))
                            evidence = str(entry.get("evidence", "")).strip()
                            if code in _ALLOWED_LLM_ISSUE_CODES and evidence:
                                state.llm_issues.append(
                                    AuditIssue(
                                        code=code,  # type: ignore[arg-type]
                                        severity="discard",
                                        title=str(entry.get("title", "Hallazgo Agéntico LLM")),
                                        detail=str(entry.get("detail", "")),
                                        evidence=evidence[:200],
                                    )
                                )
                    except Exception:
                        state.agent_reasoning = raw_content[:300]
                return

            messages.append(
                {
                    "role": "assistant",
                    "content": assistant_msg.get("content") or "",
                    "tool_calls": tool_calls,
                }
            )
            for tc in tool_calls:
                tc_id = str(tc.get("id") or f"call_{iteration}")
                fn_info = tc.get("function") or {}
                fn_name = str(fn_info.get("name") or "").strip()
                state.llm_tool_calls_count += 1
                tool_result = await self._exec_tool(
                    state,
                    fn_name,
                    source=f"llm_tool_loop#{iteration}",
                    force=False,
                )
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc_id,
                        "name": fn_name,
                        "content": json.dumps(tool_result, ensure_ascii=False),
                    }
                )

    async def _node_agent_tool_reasoning(self, state: ProposalAgentState) -> None:
        await self._run_llm_tool_loop(state)
        # Garantizar que todas las herramientas deterministas requeridas queden ejecutadas
        for required_tool in (
            "verify_hardware_and_power",
            "search_web_market_prices",
            "calculate_real_tco_bcv",
        ):
            if required_tool not in state.executed_tools:
                await self._exec_tool(
                    state,
                    required_tool,
                    source="graph_deterministic_fallback",
                    force=False,
                )

    async def _node_synthesize_verdict(self, state: ProposalAgentState) -> None:
        assert state.proposal is not None
        assert state.financial is not None
        assert state.market_refs is not None

        prop = state.proposal
        ev = self.ranker.build_evaluation(
            proposal=prop,
            project=state.project,
            market_refs=state.market_refs,
            financial=state.financial,
            extra_issues=state.llm_issues,
        )
        state.evaluation = ev

        if ev.arithmetic.passed:
            self._emit(
                stage="arithmetic",
                level="success",
                proposal_id=prop.proposal_id,
                message=(
                    f"Aritmética Python (Decimal) exacta para {ev.provider_name}: "
                    f"${ev.arithmetic.sum_of_subtotals:,.2f}."
                ),
            )
        else:
            self._emit(
                stage="arithmetic",
                level="alert",
                proposal_id=prop.proposal_id,
                message=(
                    f"Descuadre aritmético detectado en {ev.provider_name}: "
                    f"diferencia de ${ev.arithmetic.difference:,.2f}."
                ),
            )

        hw_ok = ev.hardware.passed and ev.power.passed
        self._emit(
            stage="hardware",
            level="success" if hw_ok else "alert",
            proposal_id=prop.proposal_id,
            message=(
                f"Compatibilidad HW y capacidad eléctrica OK para {ev.provider_name}."
                if hw_ok
                else f"Falla HW/Eléctrica en {ev.provider_name}: "
                + (
                    ev.hardware.issues[0]
                    if ev.hardware.issues
                    else (ev.power.issues[0] if ev.power.issues else "incompatibilidad")
                )
            ),
        )

        flagged_over = any(m.flagged_overprice for m in ev.market_references)
        market_snippets: list[str] = []
        market_urls: list[str] = []
        for m in ev.market_references[:2]:
            ref_str = (
                f"${m.market_reference_usd:,.2f}"
                if m.market_reference_usd is not None
                else "N/D"
            )
            brecha_str = (
                f"{'+' if m.brecha_pct >= 0 else ''}{m.brecha_pct:.1f}%"
                if m.brecha_pct is not None
                else "N/D"
            )
            urls = [str(s.get("url") or "").strip() for s in m.sources[:2] if s.get("url")]
            market_urls.extend(urls)
            url_txt = f" ({', '.join(urls)})" if urls else ""
            market_snippets.append(
                f"{m.component_label}: ofertado ${m.proposed_unit_price_usd:,.2f} vs "
                f"ref {ref_str} (brecha {brecha_str}, modo={m.source_mode}){url_txt}"
            )

        market_msg = (
            f"🌐 Mercado Web ({ev.provider_name}): " + " | ".join(market_snippets)
            if market_snippets
            else f"🌐 Mercado Web ({ev.provider_name}): sin ítems contrastados."
        )
        self._emit(
            stage="market",
            level="warning" if flagged_over else "info",
            proposal_id=prop.proposal_id,
            message=market_msg,
            details={
                "source_modes": [m.source_mode for m in ev.market_references],
                "urls": market_urls[:4],
                "flagged_overprice": flagged_over,
            },
        )

        has_extras = (
            ev.financial.shipping_freight_usd
            + ev.financial.installation_usd
            + ev.financial.hidden_surcharges_usd
        ) > Decimal("0.00")
        self._emit(
            stage="financial",
            level="warning"
            if ev.financial.hidden_surcharges_usd > Decimal("0.00")
            else "info",
            proposal_id=prop.proposal_id,
            message=(
                f"TCO BCV de {ev.provider_name}: ${ev.financial.tco_usd:,.2f} USD "
                f"(Bs. {ev.financial.tco_ves:,.2f})"
                + (" — incluye ajustes/fletes." if has_extras else ".")
            ),
        )

    async def run_proposal(
        self,
        *,
        raw_bytes: bytes | None = None,
        filename: str = "",
        proposal: IngestedProposal | None = None,
        project: ProjectRequirement | None = None,
        project_location: str = "Caracas",
        bcv_rate: Decimal | None = None,
        enable_llm_tool_loop: bool = False,
    ) -> ProposalAgentState:
        """Ejecuta el grafo agéntico completo sobre una propuesta y retorna el estado final."""
        state = ProposalAgentState(
            raw_bytes=raw_bytes,
            filename=filename or (proposal.filename if proposal else ""),
            proposal=proposal,
            project=project,
            project_location=project_location,
            bcv_rate=bcv_rate,
            enable_llm_tool_loop=enable_llm_tool_loop,
        )

        def _on_transition(tr: GraphTransition) -> None:
            pid = state.proposal.proposal_id if state.proposal else None
            self._emit(
                stage="graph",
                level="info",
                proposal_id=pid,
                message=f"Grafo [{tr.from_node} → {tr.to_node}]: {tr.reason}",
                details={"step": tr.step, "from": tr.from_node, "to": tr.to_node},
            )

        await self.graph.ainvoke(state, max_steps=16, on_transition=_on_transition)
        return state
