"""Ponderación técnica, ranking estricto (válidas primero) y orquestación Fase 2."""

from __future__ import annotations

import asyncio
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


def _score_performance(proposal: IngestedProposal) -> tuple[float, list[str]]:
    text = _full_proposal_text(proposal).lower()
    reasons: list[str] = []
    score = 30.0

    # CPU
    if "14700k" in text:
        score += 22.0
        reasons.append("CPU gama alta i7-14700K multi-hilo para docente/renderizado")
    elif "7900" in text:
        score += 20.0
        reasons.append("CPU gama alta Ryzen 9 7900 multi-hilo para docente/renderizado")
    elif "13700" in text or "14700" in text or "7700" in text:
        score += 16.0
        reasons.append("CPU 8–16 núcleos de generación vigente")
    elif "7600x" in text or "7600" in text or "14400" in text:
        score += 12.0
        reasons.append("CPU 6–10 núcleos media-alta")

    # GPU para 3D / CUDA / Video
    if "4070 super" in text:
        score += 26.0
        reasons.append("GPU RTX 4070 / 4070 Super 12GB en laboratorio para diseño 3D y CUDA")
    elif "4070" in text and "4060" not in text:
        score += 22.0
        reasons.append("GPU RTX 4070 12GB ideal para diseño 3D y CUDA")
    elif "4060 ti" in text and "16gb" in text:
        score += 20.0
        reasons.append("GPU RTX 4060 Ti 16GB VRAM para modelado y edición pesada")
    elif "4060 ti" in text:
        score += 16.0
    elif "4060" in text:
        score += 13.0
        reasons.append("GPU RTX 4060 8GB con aceleración CUDA")
    elif "3060" in text and "12gb" in text:
        score += 11.0
        reasons.append("GPU RTX 3060 12GB VRAM")
    elif "rx 7600" in text:
        score += 9.0

    # RAM y Almacenamiento
    if "64gb" in text and "32gb" in text:
        score += 10.0
        reasons.append("32GB RAM en estudiantes + 64GB en docente")
    elif "32gb" in text:
        score += 6.0
    else:
        score += 3.0

    if "2tb" in text:
        score += 6.0
        reasons.append("Almacenamiento NVMe de 1TB–2TB")
    elif "1tb" in text and "512gb" not in text:
        score += 5.0
        reasons.append("Almacenamiento NVMe de 1TB en todas las estaciones")
    elif "1tb" in text:
        score += 4.0
    else:
        score += 2.0

    return min(100.0, score), reasons


def _score_protection_and_peripherals(
    proposal: IngestedProposal, power: PowerCapacityResult
) -> tuple[float, list[str]]:
    text = _full_proposal_text(proposal).lower()
    reasons: list[str] = []

    prot_map = {
        "ups_pure_sine": 58.0,
        "ups_interactive": 48.0,
        "avr_surge": 34.0,
        "avr": 26.0,
        "surge_only": 20.0,
        "unknown": 10.0,
    }
    score = prot_map.get(power.protection_type, 15.0)
    if power.protection_type in ("ups_pure_sine", "ups_interactive"):
        reasons.append(f"Respaldo eléctrico real con UPS ({power.protection_type})")
    elif power.protection_type in ("avr_surge", "avr"):
        reasons.append("Protección mediante regulador AVR")

    if "proart" in text or "100% srgb" in text or "qhd" in text or "1440p" in text:
        score += 26.0
        reasons.append("Monitores profesionales calibrados/QHD")
    elif "ips" in text:
        score += 18.0

    if "mecánico" in text or "mecanico" in text or "keychron" in text or "k845" in text:
        score += 16.0
        reasons.append("Periféricos mecánicos/alta durabilidad")
    elif "redragon" in text or "logitech" in text:
        score += 11.0
    else:
        score += 7.0

    return min(100.0, score), reasons


def _score_warranty_and_support(proposal: IngestedProposal) -> tuple[float, list[str]]:
    text = f"{proposal.warranty} {proposal.notes} {proposal.visible_text}".lower()
    reasons: list[str] = []
    score = 35.0

    m_months = re.search(r"(\d{1,2})\s*(?:meses|m\b)", text)
    months = int(m_months.group(1)) if m_months else 12
    if months >= 24:
        score += 40.0
        reasons.append(f"Garantía extendida de {months} meses")
    elif months >= 18:
        score += 28.0
        reasons.append(f"Garantía de {months} meses")
    else:
        score += 15.0

    if "24h" in text or "semestral" in text or "presencial" in text:
        score += 20.0
        reasons.append("Soporte en sitio prioritario (24h/preventivo)")
    elif "48h" in text or "en sitio" in text:
        score += 10.0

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

        perf_score, perf_reasons = _score_performance(proposal)
        prot_score, prot_reasons = _score_protection_and_peripherals(proposal, power)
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

            # Orden: calidad técnica combinada (desempate por menor TCO si están dentro de 3 pts)
            def _tech_quality(ev: ProposalEvaluation) -> float:
                ts = ev.technical_score
                return (
                    0.55 * ts.performance_score
                    + 0.28 * ts.protection_peripherals_score
                    + 0.17 * ts.warranty_support_score
                )

            # Ordenamiento con regla explícita de equivalencia técnica (<= 3.0 pts -> menor TCO)
            valid.sort(key=lambda e: (-_tech_quality(e), e.financial.tco_usd, e.proposal_id))
            for i in range(len(valid)):
                for j in range(i + 1, len(valid)):
                    if abs(_tech_quality(valid[i]) - _tech_quality(valid[j])) <= 3.0:
                        if valid[j].financial.tco_usd < valid[i].financial.tco_usd:
                            valid[i], valid[j] = valid[j], valid[i]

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
            market_refs = await self.market_researcher.research_proposal(prop)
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
