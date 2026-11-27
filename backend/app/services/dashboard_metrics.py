"""Agregación en vivo de métricas ejecutivas reales desde SQLite y la bóveda cifrada."""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any

from sqlalchemy import select

from app.config import get_settings
from app.db.database import (
    CARACAS_TZ,
    EvaluationRow,
    HumanReviewRow,
    IssuedDocumentRow,
    ProviderHistoryRow,
)
from app.services.evaluation_store import PROJECT_STATES, EvaluationManager

TWO_DECIMALS = Decimal("0.01")
ONE_DECIMAL = Decimal("0.1")

DISCARD_CAUSE_LABELS: dict[str, str] = {
    "incomplete_scope": "Alcance incompleto",
    "hardware_incompatibility": "Incompatibilidad técnica",
    "insufficient_power": "Capacidad / energía insuficiente",
    "obsolete_or_refurbished": "Obsoleto / calidad inferior",
    "abusive_cost_or_terms": "Sobreprecio / condición abusiva",
    "arithmetic_error": "Error aritmético",
    "prompt_injection": "Prompt Injection / manipulación IA",
}


def _to_decimal(val: Any) -> Decimal | None:
    if val is None:
        return None
    try:
        return Decimal(str(val).strip())
    except (InvalidOperation, ValueError):
        return None


def _round2(val: Decimal) -> float:
    return float(val.quantize(TWO_DECIMALS, rounding=ROUND_HALF_UP))


def _parse_iso_date(iso_str: str | None) -> datetime | None:
    if not iso_str:
        return None
    try:
        dt = datetime.fromisoformat(iso_str)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=CARACAS_TZ)
        return dt.astimezone(CARACAS_TZ)
    except ValueError:
        return None


def build_dashboard_summary(
    mgr: EvaluationManager,
    days: int = 30,
) -> dict[str, Any]:
    """Calcula KPIs, series temporales y alertas reales directamente desde SQLite."""
    safe_days = max(1, min(int(days), 365))
    now_dt = datetime.now(CARACAS_TZ).replace(microsecond=0)
    today_date = now_dt.date()
    window_dates = [
        (today_date - timedelta(days=offset)).isoformat()
        for offset in range(safe_days - 1, -1, -1)
    ]
    window_set = set(window_dates)

    # 1. Proyectos, estados y comparativa TCO recomendado vs presupuesto de referencia
    projects_by_status_counts: dict[str, int] = {state: 0 for state in PROJECT_STATES}
    active_projects = 0
    adjudicated_projects = 0
    closed_projects = 0
    latest_bcv_rate: Decimal | None = None

    total_budget_dec = Decimal("0.00")
    total_rec_tco_dec = Decimal("0.00")
    total_savings_dec = Decimal("0.00")
    compared_count = 0
    tco_vs_budget_items: list[dict[str, Any]] = []

    projects_list = sorted(
        mgr.projects.values(),
        key=lambda p: p.created_at or "",
        reverse=True,
    )
    for proj in projects_list:
        status_label = proj.status if proj.status in projects_by_status_counts else "En recepción"
        projects_by_status_counts[status_label] += 1
        if proj.status != "Cerrado":
            active_projects += 1
        if proj.status == "Adjudicado":
            adjudicated_projects += 1
        elif proj.status == "Cerrado":
            closed_projects += 1

        if latest_bcv_rate is None and proj.bcv_rate_usd_ves and proj.bcv_rate_usd_ves > 0:
            latest_bcv_rate = proj.bcv_rate_usd_ves

        latest_eval_id = proj.evaluation_ids[-1] if proj.evaluation_ids else None
        latest_report = mgr.get_report(latest_eval_id) if latest_eval_id else None
        rec = latest_report.get("recommended") if latest_report else None
        rep_bcv = _to_decimal(latest_report.get("bcv_rate_usd_ves")) if latest_report else None
        if rep_bcv and rep_bcv > 0:
            latest_bcv_rate = rep_bcv

        budget_dec = _to_decimal(proj.reference_budget_usd)
        rec_tco_dec = _to_decimal(rec.get("tco_usd")) if rec else None
        eff_bcv = rep_bcv or proj.bcv_rate_usd_ves

        if budget_dec is not None and budget_dec > 0 and rec_tco_dec is not None:
            delta_dec = budget_dec - rec_tco_dec
            total_budget_dec += budget_dec
            total_rec_tco_dec += rec_tco_dec
            total_savings_dec += delta_dec
            compared_count += 1
            savings_pct = float(
                ((delta_dec / budget_dec) * Decimal("100")).quantize(
                    ONE_DECIMAL, rounding=ROUND_HALF_UP
                )
            )
        else:
            delta_dec = None
            savings_pct = None

        if rec_tco_dec is not None or (budget_dec is not None and budget_dec > 0):
            tco_vs_budget_items.append(
                {
                    "project_id": proj.project_id,
                    "name": proj.name,
                    "status": proj.status,
                    "recommended_provider": rec.get("provider_name") if rec else None,
                    "reference_budget_usd": _round2(budget_dec) if budget_dec is not None else None,
                    "recommended_tco_usd": _round2(rec_tco_dec) if rec_tco_dec is not None else None,
                    "delta_usd": _round2(delta_dec) if delta_dec is not None else None,
                    "savings_pct": savings_pct,
                    "bcv_rate_usd_ves": float(eff_bcv) if eff_bcv else None,
                    "latest_evaluation_id": latest_eval_id,
                    "created_at": proj.created_at,
                }
            )

    # Priorizar proyectos con ambos valores (presupuesto + TCO recomendado) para el gráfico
    tco_vs_budget_items.sort(
        key=lambda item: (
            0 if (item["reference_budget_usd"] is not None and item["recommended_tco_usd"] is not None) else 1,
            item.get("created_at") or "",
        ),
    )
    # Reordenar dejando los comparables más recientes primero
    comparable_items = [
        it for it in tco_vs_budget_items
        if it["reference_budget_usd"] is not None and it["recommended_tco_usd"] is not None
    ]
    partial_items = [
        it for it in tco_vs_budget_items
        if it["reference_budget_usd"] is None or it["recommended_tco_usd"] is None
    ]
    tco_vs_budget = (comparable_items + partial_items)[:10]

    # 2. Evaluaciones, duración promedio, tasa de descarte y serie diaria
    daily_evals: dict[str, dict[str, int]] = {
        d: {"total": 0, "completed": 0, "valid_proposals": 0, "discarded_proposals": 0}
        for d in window_dates
    }
    total_evaluations = 0
    completed_evaluations = 0
    running_evaluations = 0
    failed_evaluations = 0
    total_valid = 0
    total_discarded = 0
    durations_sec: list[float] = []

    with mgr.db.session() as s:
        eval_rows = s.scalars(
            select(EvaluationRow).order_by(EvaluationRow.created_at.asc())
        ).all()
        hist_rows = s.scalars(select(ProviderHistoryRow)).all()
        review_rows = s.scalars(select(HumanReviewRow)).all()
        issued_rows = s.scalars(select(IssuedDocumentRow)).all()

    for ev in eval_rows:
        total_evaluations += 1
        if ev.status == "completed":
            completed_evaluations += 1
            total_valid += int(ev.valid_count or 0)
            total_discarded += int(ev.discarded_count or 0)
        elif ev.status in ("queued", "running"):
            running_evaluations += 1
        elif ev.status == "failed":
            failed_evaluations += 1

        ev_bcv = _to_decimal(ev.bcv_rate_usd_ves)
        if ev_bcv and ev_bcv > 0:
            latest_bcv_rate = ev_bcv

        created_dt = _parse_iso_date(ev.created_at)
        finished_dt = _parse_iso_date(ev.finished_at)
        if ev.status == "completed" and created_dt and finished_dt:
            diff_sec = (finished_dt - created_dt).total_seconds()
            if diff_sec >= 0:
                durations_sec.append(diff_sec)

        if created_dt:
            day_key = created_dt.date().isoformat()
            if day_key in daily_evals:
                daily_evals[day_key]["total"] += 1
                if ev.status == "completed":
                    daily_evals[day_key]["completed"] += 1
                    daily_evals[day_key]["valid_proposals"] += int(ev.valid_count or 0)
                    daily_evals[day_key]["discarded_proposals"] += int(ev.discarded_count or 0)

    total_proposals = total_valid + total_discarded
    discard_rate_pct = (
        float(
            (Decimal(total_discarded) / Decimal(total_proposals) * Decimal("100")).quantize(
                ONE_DECIMAL, rounding=ROUND_HALF_UP
            )
        )
        if total_proposals > 0
        else 0.0
    )
    avg_evaluation_seconds = (
        round(sum(durations_sec) / len(durations_sec), 1)
        if durations_sec
        else None
    )

    if latest_bcv_rate is None:
        cfg_bcv = _to_decimal(get_settings().bcv_rate_usd_ves)
        if cfg_bcv and cfg_bcv > 0:
            latest_bcv_rate = cfg_bcv

    savings_ves_dec = (
        total_savings_dec * latest_bcv_rate
        if latest_bcv_rate is not None
        else Decimal("0.00")
    )

    # 3. Causas de descarte (7 causas oficiales desde historial cifrado)
    discard_counter: Counter[str] = Counter({code: 0 for code in DISCARD_CAUSE_LABELS})
    for h in hist_rows:
        raw_codes = mgr.db._dec_str(h.discard_codes_json, aad=f"phist:{h.id}:codes")
        if not raw_codes:
            continue
        try:
            parsed = json.loads(raw_codes)
        except json.JSONDecodeError:
            continue
        if isinstance(parsed, list):
            for code in parsed:
                c_str = str(code).strip()
                if c_str in discard_counter:
                    discard_counter[c_str] += 1

    discard_causes = [
        {
            "code": code,
            "label": DISCARD_CAUSE_LABELS[code],
            "count": count,
        }
        for code, count in sorted(
            discard_counter.items(),
            key=lambda kv: (-kv[1], kv[0]),
        )
    ]

    # 4. Proveedores y Top 5 con más alertas/reincidencia
    providers = mgr.db.list_providers()
    prompt_injection_incidents = sum(
        int(p.get("prompt_injection_incidents") or 0) for p in providers
    )
    providers_with_alerts = sum(1 for p in providers if p.get("alerts"))

    risky_candidates: list[dict[str, Any]] = []
    for p in providers:
        pi = int(p.get("prompt_injection_incidents") or 0)
        arith = int(p.get("arithmetic_incidents") or 0)
        over = int(p.get("overprice_incidents") or 0)
        other = int(p.get("other_discard_incidents") or 0)
        total_inc = pi + arith + over + other
        discarded_p = int(p.get("discarded_participations") or 0)
        alerts = p.get("alerts") or []
        if total_inc > 0 or discarded_p > 0 or len(alerts) > 0:
            risky_candidates.append(
                {
                    "provider_id": p["provider_id"],
                    "name": p["name"],
                    "rif": p.get("rif") or "",
                    "total_participations": int(p.get("total_participations") or 0),
                    "valid_participations": int(p.get("valid_participations") or 0),
                    "discarded_participations": discarded_p,
                    "prompt_injection_incidents": pi,
                    "arithmetic_incidents": arith,
                    "overprice_incidents": over,
                    "other_discard_incidents": other,
                    "total_incidents": total_inc,
                    "alerts": alerts,
                }
            )
    risky_candidates.sort(
        key=lambda item: (
            -item["prompt_injection_incidents"],
            -item["total_incidents"],
            -item["discarded_participations"],
            -item["total_participations"],
        )
    )
    top_risky_providers = risky_candidates[:5]

    # 5. Revisiones humanas y Actas firmadas emitidas
    reviews_by_decision: Counter[str] = Counter()
    for r in review_rows:
        dec = mgr.db._dec_str(r.decision, aad=f"rev:{r.id}:dec") or "Sin clasificar"
        reviews_by_decision[dec] += 1

    issued_by_type: Counter[str] = Counter()
    for doc in issued_rows:
        issued_by_type[doc.doc_type or "otro"] += 1

    # 6. Bitácora SHA-256 e integridad de cadena
    chain_valid, audit_entries = mgr.db.verify_audit_chain()
    audit_by_day: Counter[str] = Counter()
    audit_by_role: Counter[str] = Counter()
    audit_by_action: Counter[str] = Counter()
    for entry in audit_entries:
        dt = _parse_iso_date(entry.get("timestamp"))
        if dt:
            day_k = dt.date().isoformat()
            if day_k in window_set:
                audit_by_day[day_k] += 1
        audit_by_role[entry.get("role") or "desconocido"] += 1
        audit_by_action[entry.get("action") or "otro"] += 1

    return {
        "days": safe_days,
        "generated_at": now_dt.isoformat(),
        "bcv_rate_usd_ves": float(latest_bcv_rate) if latest_bcv_rate is not None else None,
        "kpis": {
            "total_projects": len(projects_list),
            "active_projects": active_projects,
            "adjudicated_projects": adjudicated_projects,
            "closed_projects": closed_projects,
            "total_evaluations": total_evaluations,
            "completed_evaluations": completed_evaluations,
            "running_evaluations": running_evaluations,
            "failed_evaluations": failed_evaluations,
            "total_proposals_evaluated": total_proposals,
            "valid_proposals": total_valid,
            "discarded_proposals": total_discarded,
            "discard_rate_pct": discard_rate_pct,
            "avg_evaluation_seconds": avg_evaluation_seconds,
            "estimated_savings_usd": _round2(total_savings_dec),
            "estimated_savings_ves": _round2(savings_ves_dec),
            "total_reference_budget_usd": _round2(total_budget_dec),
            "total_recommended_tco_usd": _round2(total_rec_tco_dec),
            "budget_compared_projects": compared_count,
            "prompt_injection_incidents": prompt_injection_incidents,
            "total_providers": len(providers),
            "providers_with_alerts": providers_with_alerts,
            "issued_documents_count": len(issued_rows),
            "issued_documents_by_type": dict(issued_by_type),
            "human_reviews_count": len(review_rows),
            "human_reviews_by_decision": dict(reviews_by_decision),
        },
        "projects_by_status": [
            {"status": state, "count": projects_by_status_counts[state]}
            for state in PROJECT_STATES
        ],
        "evaluations_timeseries": [
            {"date": d, **daily_evals[d]} for d in window_dates
        ],
        "discard_causes": discard_causes,
        "top_risky_providers": top_risky_providers,
        "tco_vs_budget": tco_vs_budget,
        "audit_activity": {
            "total_events": len(audit_entries),
            "by_day": [{"date": d, "count": audit_by_day.get(d, 0)} for d in window_dates],
            "by_role": [
                {"role": role, "count": cnt}
                for role, cnt in audit_by_role.most_common()
            ],
            "top_actions": [
                {"action": act, "count": cnt}
                for act, cnt in audit_by_action.most_common(6)
            ],
        },
        "chain_integrity": {
            "chain_valid": chain_valid,
            "total_entries": len(audit_entries),
            "latest_hash": audit_entries[0]["entry_hash"] if audit_entries else None,
        },
    }
