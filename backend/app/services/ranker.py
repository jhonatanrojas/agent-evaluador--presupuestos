"""Ponderación técnica, ranking estricto (válidas primero) y orquestación Fase 2."""

from __future__ import annotations

import asyncio
import json
import re
from decimal import Decimal

from app.models.audit import (
    FinancialBreakdown,
    MarketPriceReference,
    PowerCapacityResult,
    ProposalEvaluation,
    TechnicalScoreBreakdown,
)
from app.models.proposal import IngestedProposal, ProjectRequirement
from app.services.deterministic_auditor import DeterministicAuditor, _full_proposal_text
from app.services.financial import FinancialNormalizer
from app.services.market_search import MarketPriceResearcher
from app.services.openrouter_client import OpenRouterClient


def _score_station_hw(text: str, role_prefix: str = "") -> tuple[float, list[str]]:
    """Puntúa hardware de una estación (CPU, GPU/VRAM, RAM y almacenamiento NVMe)."""
    low = (text or "").lower()
    reasons: list[str] = []
    score = 26.0

    # CPU (evitando colisión con numeración Radeon RX 7600/7700/7800/7900)
    if re.search(
        r"\b(?:14900\w*|13900\w*|7950\w*|9950\w*|9900\w*|core\s+ultra\s+9|xeon\s+w[579]-\d{4}\w*)\b",
        low,
    ):
        score += 25.0
        reasons.append(f"{role_prefix}CPU tope de gama multi-hilo")
    elif re.search(r"(?<!rx\s)\b(?:7900\w*|14700k\w*|13700k\w*)\b", low):
        score += 23.0
        reasons.append(f"{role_prefix}CPU gama alta multi-hilo para renderizado")
    elif re.search(
        r"(?<!rx\s)\b(?:14700\w*|13700\w*|core\s+ultra\s+7)\b",
        low,
    ):
        score += 20.0
        reasons.append(f"{role_prefix}CPU 16–20 núcleos de alto rendimiento multi-hilo")
    elif re.search(r"(?<!rx\s)\b(?:7700x?|9700\w*|7800x3d)\b", low):
        score += 17.0
        reasons.append(f"{role_prefix}CPU 8 núcleos de generación vigente")
    elif re.search(r"\b(?:14600\w*|13600\w*|9600\w*|core\s+ultra\s+5)\b", low):
        score += 15.5
        reasons.append(f"{role_prefix}CPU gama media-alta multi-núcleo")
    elif re.search(r"\b(?:14400\w*|13400\w*)\b", low):
        score += 14.0
        reasons.append(f"{role_prefix}CPU 10 núcleos media-alta")
    elif re.search(r"(?<!rx\s)\b7600x?\b", low):
        score += 12.0
        reasons.append(f"{role_prefix}CPU 6 núcleos media-alta")
    else:
        score += 8.0

    # GPU para diseño 3D / CUDA / edición de video
    if re.search(r"\b(?:rtx\s*)?4090\b", low):
        score += 32.0
        reasons.append(f"{role_prefix}GPU RTX 4090 máxima aceleración 3D/CUDA")
    elif re.search(r"\b(?:rtx\s*)?(?:4080|4000\s*ada)\b", low):
        score += 29.0
        reasons.append(f"{role_prefix}GPU workstation/alta gama 3D/CUDA")
    elif re.search(r"\b(?:rtx\s*)?4070\s*ti(?:\s*super)?\b", low):
        score += 27.0
        reasons.append(f"{role_prefix}GPU RTX 4070 Ti para diseño 3D y video")
    elif re.search(r"\b(?:rtx\s*)?(?:4070\s*super|5070)\b", low):
        score += 26.0
        reasons.append(f"{role_prefix}GPU RTX 4070 Super / 5070 12GB para diseño 3D y CUDA")
    elif re.search(r"\b(?:rtx\s*)?(?:4070|2000\s*ada)\b|\b3080\b|\brx\s*7900\s*xt\b", low):
        score += 23.0
        reasons.append(f"{role_prefix}GPU gama alta 12GB–16GB ideal para diseño 3D y CUDA")
    elif re.search(r"\brx\s*7800\s*xt\b|\brtx\s*a2000\b", low) or (
        re.search(r"\b(?:rtx\s*)?4060\s*ti\b", low) and "16gb" in low
    ):
        score += 20.0
        reasons.append(f"{role_prefix}GPU profesional/16GB VRAM para modelado y edición pesada")
    elif re.search(r"\b(?:rtx\s*)?4060\s*ti\b|\b3070\b|\brx\s*7700\s*xt\b", low):
        score += 16.0
        reasons.append(f"{role_prefix}GPU gama media-alta para 3D y video")
    elif re.search(r"\b(?:rtx\s*)?(?:4060|5060)\b", low):
        score += 13.0
        reasons.append(f"{role_prefix}GPU RTX 4060/5060 con aceleración CUDA")
    elif re.search(r"\b(?:rtx\s*)?3060\b", low) and "12gb" in low:
        score += 11.5
        reasons.append(f"{role_prefix}GPU RTX 3060 12GB VRAM")
    elif re.search(r"\b(?:rtx\s*)?3060\b|\brx\s*7600\b", low):
        score += 9.5
    else:
        score += 6.0

    # RAM (capacidad + bono DDR5)
    if re.search(r"\b(?:64|128)\s*gb\b", low):
        score += 10.0
    elif re.search(r"\b32\s*gb\b", low):
        score += 7.5
    elif re.search(r"\b16\s*gb\b", low):
        score += 4.0
    else:
        score += 2.0
    if "ddr5" in low:
        score += 2.0
    if "ecc" in low or "rdimm" in low:
        score += 1.5
    if re.search(r"\b1\s*x\s*(?:8|16|32)\s*gb\b", low):
        score -= 1.5  # single-channel reduce ancho de banda de memoria

    # Almacenamiento NVMe
    if re.search(r"\b[24]\s*tb\b", low):
        score += 7.0
    elif re.search(r"\b1\s*tb\b", low):
        score += 5.5
    elif re.search(r"\b512\s*gb\b", low):
        score += 2.5
    else:
        score += 1.5

    return min(100.0, score), reasons


def _score_generic_sector_performance(
    proposal: IngestedProposal, project: ProjectRequirement | None
) -> tuple[float, list[str]]:
    """Puntúa propuestas de cualquier rubro institucional (salud, energía, HVAC, obras, transporte, servicios)."""
    text = _full_proposal_text(proposal).lower()
    reasons: list[str] = []
    score = 48.0

    detailed_specs = sum(1 for it in proposal.line_items if len((it.specification or "").strip()) >= 12)
    score += min(18.0, detailed_specs * 4.5)
    if detailed_specs > 0:
        reasons.append(f"Especificación técnica detallada en {detailed_specs} renglón(es)")

    if re.search(
        r"\b(?:iso\s*\d+|covenin|sencamer|ce\b|fda\b|ul\b|ieee|ashrae|mpps|registro\s+sanitario)\b",
        text,
    ):
        score += 14.0
        reasons.append("Certificaciones y cumplimiento normativo verificable")

    if re.search(r"\b(?:nuevo|original|f[aá]brica|sellad[oa])\b", text):
        score += 6.0

    if project and project.items_requeridos:
        matched_reqs = sum(
            1
            for req in project.items_requeridos
            if any(kw in text for kw in (req.get("keywords") or []))
        )
        coverage = matched_reqs / max(1, len(project.items_requeridos))
        score += round(coverage * 14.0, 2)
        if matched_reqs == len(project.items_requeridos):
            reasons.append("Cobertura íntegra de ítems exigidos en TdR")

    return min(100.0, score), reasons


def _score_performance(
    proposal: IngestedProposal, project: ProjectRequirement | None = None
) -> tuple[float, list[str]]:
    """Evalúa rendimiento técnico (10+1 en laboratorio TI o criterios del rubro institucional)."""
    full_txt = _full_proposal_text(proposal)
    has_pc = bool(
        re.search(
            r"\b(?:ryzen|core\s+i[3579]|core\s+ultra|xeon|rtx\s*\d{4}|gtx\s*\d{3,4}|rx\s*\d{4})\b",
            full_txt,
            re.I,
        )
    )
    if project is not None and project.rubro_detectado not in {"general", "ti_computacion"} and not has_pc:
        return _score_generic_sector_performance(proposal, project)

    student_parts: list[str] = []
    teacher_parts: list[str] = []
    unlabeled_hw_parts: list[str] = []
    _hw_kws = (
        "procesador",
        "cpu",
        "placa",
        "ram",
        "memoria",
        "almacenamiento",
        "disco",
        "nvme",
        "ssd",
        "gpu",
        "gráfica",
        "grafica",
        "rtx",
        "rx ",
        "ryzen",
        "core i",
        "xeon",
    )

    for item in proposal.line_items:
        nm = item.item_name.lower()
        seg = f"{item.item_name} {item.specification}"
        if re.search(r"(?:estudiant|alumno|aprendiz|\[\s*est\b)", nm):
            student_parts.append(seg)
        elif re.search(r"(?:docent|profesor|instructor|maestr|\[\s*doc\b)", nm):
            teacher_parts.append(seg)
        elif any(k in seg.lower() for k in _hw_kws):
            unlabeled_hw_parts.append(seg)

    if not student_parts and teacher_parts and unlabeled_hw_parts:
        student_parts = unlabeled_hw_parts

    if student_parts and teacher_parts:
        s_score, s_reasons = _score_station_hw(" ".join(student_parts), "Estudiantes: ")
        t_score, t_reasons = _score_station_hw(" ".join(teacher_parts), "Docente: ")
        combined = 0.78 * s_score + 0.22 * t_score
        reasons = list(dict.fromkeys([*s_reasons[:3], *t_reasons[:2]]))
        return min(100.0, combined), reasons

    if has_pc or any(k in full_txt.lower() for k in ("estaci", "workstation", "computadora")):
        return _score_station_hw(full_txt)
    return _score_generic_sector_performance(proposal, project)


def _score_protection_and_peripherals(
    proposal: IngestedProposal,
    power: PowerCapacityResult,
    project: ProjectRequirement | None = None,
) -> tuple[float, list[str]]:
    text = _full_proposal_text(proposal).lower()
    has_pc = bool(
        re.search(
            r"\b(?:ryzen|core\s+i[3579]|core\s+ultra|xeon|rtx\s*\d{4}|gtx\s*\d{3,4}|rx\s*\d{4})\b",
            text,
        )
    )
    if project is not None and project.rubro_detectado not in {"general", "ti_computacion"} and not has_pc:
        reasons: list[str] = []
        score = 52.0
        if re.search(r"\b(?:ats|transferencia\s+autom[aá]tica|ups|respaldo|redundan|protecci[oó]n)\b", text):
            score += 18.0
            reasons.append("Respaldo operativo / transferencia o protección integrada")
        if re.search(r"instalaci[oó]n|puesta\s+en\s+marcha|montaje|calibraci[oó]n|capacitaci[oó]n", text):
            score += 18.0
            reasons.append("Instalación, calibración y puesta en marcha en sitio")
        if power.passed:
            score += 12.0
        return min(100.0, score), reasons

    reasons = []

    prot_map = {
        "ups_pure_sine": 58.0,
        "ups_interactive": 48.0,
        "avr_surge": 39.0,
        "avr": 26.0,
        "surge_only": 20.0,
        "unknown": 10.0,
    }
    score = prot_map.get(power.protection_type, 15.0)
    if power.protection_type in ("ups_pure_sine", "ups_interactive"):
        reasons.append(f"Respaldo eléctrico real con UPS ({power.protection_type})")
    elif power.protection_type in ("avr_surge", "avr"):
        reasons.append("Protección mediante regulador AVR")

    if "4k" in text or "ultrasharp" in text or "thinkvision" in text or "dci-p3" in text:
        score += 28.0
        reasons.append("Monitores profesionales 4K/UltraSharp calibrados")
    elif "proart" in text or "100% srgb" in text or "qhd" in text or "1440p" in text:
        score += 26.0
        reasons.append("Monitores profesionales calibrados/QHD")
    elif "ips" in text:
        score += 18.0

    if (
        "mecánico" in text
        or "mecanico" in text
        or "keychron" in text
        or "k845" in text
        or "mx keys" in text
        or "mx master" in text
    ):
        score += 16.0
        reasons.append("Periféricos mecánicos/alta durabilidad")
    elif "redragon" in text or re.search(r"logitech\s+[gm]\d{2,3}", text):
        score += 11.0
    elif "logitech" in text or "genius" in text:
        score += 8.0
    else:
        score += 7.0

    return min(100.0, score), reasons


def _extract_warranty_months(proposal: IngestedProposal) -> int:
    """Extrae la duración de garantía en meses (soporta años y meses sin falsos matches)."""
    candidates = [proposal.warranty or ""]
    combined_fallback = f"{proposal.notes} {proposal.visible_text}"
    m_ctx = re.search(r"garant[ií]a[^\n|;]{0,60}", combined_fallback, re.I)
    if m_ctx:
        candidates.append(m_ctx.group(0))

    for snippet in candidates:
        low = snippet.lower()
        if not low.strip():
            continue
        m_years = re.search(r"(\d{1,2})\s*a[ñn]os?\b", low)
        if m_years:
            return int(m_years.group(1)) * 12
        m_months = re.search(r"(\d{1,2})\s*(?:meses?|m(?![a-z0-9.]))", low)
        if m_months:
            return int(m_months.group(1))
    return 12


def _score_warranty_and_support(proposal: IngestedProposal) -> tuple[float, list[str]]:
    text = f"{proposal.warranty} {proposal.notes} {proposal.visible_text}".lower()
    reasons: list[str] = []
    score = 35.0

    months = _extract_warranty_months(proposal)
    if months >= 48:
        score += 47.0
        reasons.append(f"Garantía extendida de {months} meses")
    elif months >= 24:
        score += 42.0
        reasons.append(f"Garantía extendida de {months} meses")
    elif months >= 18:
        score += 30.0
        reasons.append(f"Garantía de {months} meses")
    else:
        score += 14.0

    if any(
        k in text
        for k in ("24h", "semestral", "presencial", "nbd", "prosupport", "premier support")
    ):
        score += 18.0
        reasons.append("Soporte en sitio prioritario (24h/preventivo)")
    elif "48h" in text or "en sitio" in text:
        score += 5.0

    if "capacitación" in text or "capacitacion" in text or "cuda" in text:
        score += 5.0

    return min(100.0, score), reasons


class ProposalRanker:
    """Ordena propuestas evaluadas: válidas primero (mejor a peor), descartadas al final."""

    def __init__(
        self,
        auditor: DeterministicAuditor | None = None,
        market_researcher: MarketPriceResearcher | None = None,
        financial_normalizer: FinancialNormalizer | None = None,
    ) -> None:
        self.auditor = auditor or DeterministicAuditor()
        self.market_researcher = market_researcher or MarketPriceResearcher(
            enable_live_web=False
        )
        self.financial_normalizer = financial_normalizer or FinancialNormalizer()

    def build_evaluation(
        self,
        proposal: IngestedProposal,
        project: ProjectRequirement | None,
        market_refs: list[MarketPriceReference],
        financial: FinancialBreakdown,
        extra_issues: list | None = None,
    ) -> ProposalEvaluation:
        """Consolida los resultados deterministas en un ProposalEvaluation."""
        discard_issues, arith, scope, hardware, power = (
            self.auditor.collect_discard_issues(
                proposal=proposal,
                project=project,
                financial=financial,
                market_refs=market_refs,
            )
        )
        if extra_issues:
            discard_issues.extend(extra_issues)

        perf_score, perf_reasons = _score_performance(proposal, project=project)
        prot_score, prot_reasons = _score_protection_and_peripherals(
            proposal, power, project=project
        )
        war_score, war_reasons = _score_warranty_and_support(proposal)

        status = "discarded" if discard_issues else "valid"
        tech_score = TechnicalScoreBreakdown(
            performance_score=round(perf_score, 2),
            protection_peripherals_score=round(prot_score, 2),
            warranty_support_score=round(war_score, 2),
            tco_efficiency_score=0.0,
            overall_score=0.0,
            rationale=[*perf_reasons, *prot_reasons, *war_reasons],
        )

        return ProposalEvaluation(
            proposal_id=proposal.proposal_id,
            filename=proposal.filename,
            provider_name=proposal.provider_name or proposal.proposal_id,
            provider_rif=proposal.provider_rif,
            provider_city=proposal.provider_city,
            status=status,
            discard_reasons=discard_issues,
            arithmetic=arith,
            scope=scope,
            hardware=hardware,
            power=power,
            market_references=market_refs,
            financial=financial,
            technical_score=tech_score,
            dictamen_summary="",
        )

    @staticmethod
    def finalize_ranked_order(
        valid: list[ProposalEvaluation],
        discarded: list[ProposalEvaluation],
    ) -> list[ProposalEvaluation]:
        """Asigna posición final de ranking y dictamen resumido."""
        ordered = [*valid, *discarded]
        for idx, ev in enumerate(ordered, start=1):
            ev.rank_position = idx
            if ev.status == "valid":
                ev.dictamen_summary = (
                    f"Puesto #{idx} (VÁLIDA): {ev.provider_name} — "
                    f"TCO real ${ev.financial.tco_usd:,.2f} USD "
                    f"(Bs. {ev.financial.tco_ves:,.2f}). "
                    f"Puntaje global {ev.technical_score.overall_score:.1f}/100."
                )
            else:
                motivos = "; ".join(f"{r.title}: {r.detail}" for r in ev.discard_reasons)
                ev.dictamen_summary = (
                    f"Puesto #{idx} (DESCARTADA): {ev.provider_name} — {motivos}"
                )
        return ordered

    def rank_evaluations(
        self, evaluations: list[ProposalEvaluation]
    ) -> list[ProposalEvaluation]:
        """Separa válidas y descartadas y ordena las válidas según Sección 3.B."""
        valid = [e for e in evaluations if e.status == "valid"]
        discarded = [e for e in evaluations if e.status == "discarded"]

        if valid:
            tcos = [float(e.financial.tco_usd) for e in valid]
            min_tco = min(tcos)
            max_tco = max(tcos)
            span = max(max_tco - min_tco, 1.0)

            for ev in valid:
                tco_val = float(ev.financial.tco_usd)
                tco_eff = (
                    100.0
                    if max_tco == min_tco
                    else max(0.0, min(100.0, 100.0 * (1.0 - (tco_val - min_tco) / span)))
                )
                ts = ev.technical_score
                overall = (
                    0.50 * ts.performance_score
                    + 0.25 * ts.protection_peripherals_score
                    + 0.15 * ts.warranty_support_score
                    + 0.10 * tco_eff
                )
                ev.technical_score = ts.model_copy(
                    update={
                        "tco_efficiency_score": round(tco_eff, 2),
                        "overall_score": round(overall, 2),
                    }
                )

            def _tech_quality(ev: ProposalEvaluation) -> float:
                ts = ev.technical_score
                return (
                    0.55 * ts.performance_score
                    + 0.28 * ts.protection_peripherals_score
                    + 0.17 * ts.warranty_support_score
                )

            # Ordenamiento determinista y transitivo por clusters de equivalencia técnica (<= 2.5 pts -> menor TCO)
            valid.sort(key=lambda e: (-_tech_quality(e), e.financial.tco_usd, e.proposal_id))
            clustered: list[ProposalEvaluation] = []
            cluster: list[ProposalEvaluation] = []
            anchor_tq: float | None = None
            for ev in valid:
                tq = _tech_quality(ev)
                if anchor_tq is None or (anchor_tq - tq) <= 2.5:
                    if anchor_tq is None:
                        anchor_tq = tq
                    cluster.append(ev)
                else:
                    cluster.sort(
                        key=lambda e: (e.financial.tco_usd, -_tech_quality(e), e.proposal_id)
                    )
                    clustered.extend(cluster)
                    cluster = [ev]
                    anchor_tq = tq
            if cluster:
                cluster.sort(
                    key=lambda e: (e.financial.tco_usd, -_tech_quality(e), e.proposal_id)
                )
                clustered.extend(cluster)
            valid = clustered

        return self.finalize_ranked_order(valid, discarded)

    async def refine_valid_order_with_llm(
        self,
        valid: list[ProposalEvaluation],
        project: ProjectRequirement | None,
        openrouter_client: OpenRouterClient | None,
    ) -> list[ProposalEvaluation]:
        """Re-ranking semántico opcional sobre propuestas ya validadas según Sección 3.B."""
        if (
            len(valid) < 2
            or openrouter_client is None
            or not openrouter_client.is_configured()
        ):
            return valid

        summary_rows = [
            {
                "proposal_id": ev.proposal_id,
                "provider": ev.provider_name,
                "cpu": ev.hardware.detected_cpu,
                "ram": ev.hardware.detected_ram,
                "gpu": ev.hardware.detected_gpu,
                "protection": ev.power.protection_type,
                "tco_usd": float(ev.financial.tco_usd),
                "performance_score": ev.technical_score.performance_score,
                "protection_score": ev.technical_score.protection_peripherals_score,
                "warranty_score": ev.technical_score.warranty_support_score,
                "technical_quality": round(
                    0.55 * ev.technical_score.performance_score
                    + 0.28 * ev.technical_score.protection_peripherals_score
                    + 0.17 * ev.technical_score.warranty_support_score,
                    2,
                ),
                "rationale": ev.technical_score.rationale[:4],
            }
            for ev in valid
        ]
        is_generic_sector = (
            project is not None
            and project.rubro_detectado not in {"general", "ti_computacion"}
        )
        proj_context = (
            project.visible_text[:1200]
            if project and project.visible_text
            else (
                "Contratación pública institucional evaluada bajo criterios de cumplimiento "
                "técnico, normativa aplicable, respaldo operativo, garantía y menor Costo Total Real (TCO)."
            )
        )
        if is_generic_sector:
            assert project is not None
            system_prompt = (
                f"Eres un comité técnico-financiero que ordena SOLO propuestas ya validadas del rubro '{project.rubro_detectado}': "
                "(1) cumplimiento técnico, especificaciones superiores y certificaciones del rubro; "
                "(2) respaldo operativo/energético, instalación y puesta en marcha; "
                "(3) garantía y soporte local; (4) costo total real (TCO): la mejor no es necesariamente la más barata, "
                "pero si dos son prácticamente equivalentes en lo técnico (diferencia <= 2.5 pts en technical_quality), "
                "va primero la de menor TCO. Cuando haya brecha técnica clara (> 2.5 pts en technical_quality), "
                "respeta estrictamente la superioridad técnica. Responde únicamente en JSON válido."
            )
        else:
            system_prompt = (
                "Eres un comité técnico-financiero que ordena SOLO propuestas ya validadas "
                "según la Sección 3.B del reto: (1) calidad técnica y rendimiento para programación, "
                "diseño 3D y edición de video; (2) protección eléctrica (UPS > Supresor+AVR > solo AVR) y periféricos; "
                "(3) garantía y soporte; (4) costo total real (TCO): la mejor no es necesariamente la más barata, "
                "pero si dos son prácticamente equivalentes en lo técnico (diferencia <= 2.5 pts en technical_quality), "
                "va primero la de menor TCO. Cuando haya brecha técnica clara (> 2.5 pts en technical_quality), "
                "respeta estrictamente la superioridad técnica (CPU multi-núcleo, protección eléctrica doble/UPS y mayor garantía). "
                "Responde únicamente en JSON válido."
            )
        user_prompt = (
            f"Contexto del proyecto:\n{proj_context}\n\n"
            f"Propuestas válidas (en orden determinista preliminar):\n"
            f"{json.dumps(summary_rows, ensure_ascii=False)}\n\n"
            'Devuelve JSON exacto: {"ordered_ids": ["id1", "id2", ...], "rationale": "breve"}'
        )

        try:
            res = await asyncio.wait_for(
                openrouter_client.chat_json(
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    temperature=0.0,
                ),
                timeout=25.0,
            )
        except Exception:
            return valid

        raw_ids = res.get("ordered_ids")
        if not isinstance(raw_ids, list):
            return valid
        expected_ids = {ev.proposal_id for ev in valid}
        if len(raw_ids) != len(valid) or set(raw_ids) != expected_ids:
            return valid
        by_id = {ev.proposal_id: ev for ev in valid}
        return [by_id[str(pid)] for pid in raw_ids]

    async def evaluate_and_rank_all(
        self,
        proposals: list[IngestedProposal],
        project: ProjectRequirement | None = None,
        bcv_rate_usd_ves: Decimal | None = None,
        use_llm_crosscheck: bool = False,
    ) -> list[ProposalEvaluation]:
        """Orquesta en paralelo búsqueda de mercado, TCO, auditoría y ranking."""
        project_loc = project.location if project and project.location else "Caracas"

        async def _eval_one(prop: IngestedProposal) -> ProposalEvaluation:
            financial = self.financial_normalizer.normalize_proposal(
                prop, project_location=project_loc, bcv_rate_usd_ves=bcv_rate_usd_ves
            )
            market_refs = await self.market_researcher.research_proposal(
                prop, bcv_rate_usd_ves=bcv_rate_usd_ves
            )
            extra = []
            if use_llm_crosscheck:
                extra = await self.auditor.cross_check_with_openrouter(prop)
            return self.build_evaluation(
                proposal=prop,
                project=project,
                market_refs=market_refs,
                financial=financial,
                extra_issues=extra,
            )

        evaluated = list(await asyncio.gather(*(_eval_one(p) for p in proposals)))
        return self.rank_evaluations(evaluated)
