"""Gestor cifrado de proyectos, evaluaciones asíncronas con SSE y reportes."""

from __future__ import annotations

import asyncio
import io
import json
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, AsyncIterator
from zoneinfo import ZoneInfo

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.models.audit import ProposalEvaluation
from app.models.proposal import IngestedProposal, ProjectRequirement
from app.security.vault import VaultService, sanitize_filename
from app.services.deterministic_auditor import DeterministicAuditor
from app.services.financial import FinancialNormalizer
from app.services.ingestor import ALLOWED_EXTENSIONS, IngestionError, MultimodalIngestor
from app.services.market_search import MarketPriceResearcher
from app.services.openrouter_client import OpenRouterClient
from app.services.ranker import ProposalRanker

CARACAS_TZ = ZoneInfo("America/Caracas")


def _now_iso() -> str:
    return datetime.now(CARACAS_TZ).replace(microsecond=0).isoformat()


@dataclass
class UploadedProposalRef:
    """Referencia cifrada a un archivo de propuesta cargado en bóveda."""

    filename: str
    vault_blob_path: str
    sha256: str
    size_bytes: int


@dataclass
class ProjectRecord:
    """Proyecto o proceso de compra almacenado."""

    project_id: str
    name: str
    location: str
    reference_budget_usd: Decimal | None
    bcv_rate_usd_ves: Decimal | None
    status: str
    created_at: str
    project_requirement: ProjectRequirement | None = None
    uploaded_proposals: list[UploadedProposalRef] = field(default_factory=list)
    evaluation_ids: list[str] = field(default_factory=list)


@dataclass
class EvaluationJob:
    """Trabajo de evaluación con cola de eventos SSE y reporte cifrado."""

    evaluation_id: str
    project_id: str
    status: str = "queued"
    created_at: str = field(default_factory=_now_iso)
    finished_at: str | None = None
    enable_live_web: bool = False
    use_llm_crosscheck: bool = False
    events: list[dict[str, Any]] = field(default_factory=list)
    subscribers: list[asyncio.Queue[dict[str, Any] | None]] = field(default_factory=list)
    done: bool = False
    error_message: str | None = None
    report_vault_path: str | None = None
    _report_cache: dict[str, Any] | None = None
    _seq: int = 0


def render_markdown_report(report: dict[str, Any]) -> str:
    """Genera el Informe Ejecutivo de Factibilidad Financiera en Markdown."""
    proj = report["project"]
    rec = report.get("recommended")
    table = report.get("comparative_table", [])
    verdicts = report.get("discard_verdicts", [])

    lines: list[str] = [
        f"# Informe de Factibilidad Financiera — {proj['name']}",
        "",
        f"- **Ubicación de ejecución:** {proj['location']}",
        f"- **Tasa oficial BCV aplicada:** Bs. {report['bcv_rate_usd_ves']} / USD",
        f"- **Presupuesto referencial:** {('$' + str(proj['reference_budget_usd'])) if proj.get('reference_budget_usd') else 'No especificado (orientativo)'}",
        f"- **Propuestas evaluadas:** {report['summary']['total']} ({report['summary']['valid_count']} válidas, {report['summary']['discarded_count']} descartadas)",
        "",
    ]

    if rec:
        lines.extend(
            [
                "## 1. Propuesta Recomendada #1",
                "",
                f"- **Proveedor:** {rec['provider_name']} (`{rec['proposal_id']}`)",
                f"- **RIF / Ciudad:** {rec.get('provider_rif') or 'N/D'} — {rec.get('provider_city') or 'N/D'}",
                f"- **Costo Total Real Ajustado (TCO):** **${rec['tco_usd']:,.2f} USD** (Bs. {rec['tco_ves']:,.2f})",
                f"- **Puntaje Técnico Global:** **{rec['overall_score']:.1f} / 100**",
                f"- **Fundamentación:** {rec['dictamen_summary']}",
                "",
            ]
        )
    else:
        lines.extend(
            [
                "## 1. Propuesta Recomendada #1",
                "",
                "> Ninguna propuesta superó las 7 validaciones técnicas y financieras obligatorias.",
                "",
            ]
        )

    lines.extend(
        [
            "## 2. Tabla Comparativa (Declarado vs Costo Real Ajustado TCO)",
            "",
            "| Puesto | Proveedor | Estado | Declarado (USD) | Flete + Inst. | Recargos / Imp. | TCO Real (USD) | TCO (Bs. BCV) |",
            "|---:|---|---|---:|---:|---:|---:|---:|",
        ]
    )
    for row in table:
        extra = row["hidden_surcharges_usd"] + row["taxes_usd"]
        ship_inst = row["shipping_freight_usd"] + row["installation_usd"]
        estado = "VÁLIDA" if row["status"] == "valid" else "DESCARTADA"
        lines.append(
            f"| #{row['rank_position']} | {row['provider_name']} | {estado} | "
            f"${row['declared_total_usd']:,.2f} | ${ship_inst:,.2f} | ${extra:,.2f} | "
            f"${row['tco_usd']:,.2f} | Bs. {row['tco_ves']:,.2f} |"
        )

    lines.extend(["", "## 3. Dictamen de Descarte y Observaciones", ""])
    if not verdicts:
        lines.append("Todas las propuestas evaluadas cumplieron los criterios técnicos y financieros.")
    else:
        for v in verdicts:
            lines.append(f"### {v['provider_name']} (`{v['proposal_id']}`)")
            for issue in v["reasons"]:
                ev_txt = f" — *Evidencia:* `{issue['evidence']}`" if issue.get("evidence") else ""
                lines.append(f"- **{issue['title']}:** {issue['detail']}{ev_txt}")
            lines.append("")

    return "\n".join(lines)


def render_pdf_report(report: dict[str, Any]) -> bytes:
    """Genera el Informe Ejecutivo en PDF en memoria usando ReportLab."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=letter, title="Informe de Factibilidad Financiera")
    styles = getSampleStyleSheet()
    story: list[Any] = []

    proj = report["project"]
    rec = report.get("recommended")

    story.append(Paragraph("Informe de Factibilidad Financiera", styles["Title"]))
    story.append(
        Paragraph(
            f"<b>Proyecto:</b> {proj['name']} | <b>Ubicación:</b> {proj['location']} | "
            f"<b>Tasa BCV:</b> Bs. {report['bcv_rate_usd_ves']}/USD",
            styles["Normal"],
        )
    )
    story.append(Spacer(1, 12))

    story.append(Paragraph("1. Propuesta Recomendada #1", styles["Heading2"]))
    if rec:
        story.append(
            Paragraph(
                f"<b>{rec['provider_name']}</b> ({rec['proposal_id']}) — "
                f"TCO Real: <b>${rec['tco_usd']:,.2f} USD</b> (Bs. {rec['tco_ves']:,.2f}) — "
                f"Puntaje: {rec['overall_score']:.1f}/100.<br/>{rec['dictamen_summary']}",
                styles["Normal"],
            )
        )
    else:
        story.append(
            Paragraph("Ninguna propuesta superó los criterios de validación.", styles["Normal"])
        )
    story.append(Spacer(1, 12))

    story.append(Paragraph("2. Tabla Comparativa (Declarado vs TCO Real)", styles["Heading2"]))
    table_data = [["#", "Proveedor", "Estado", "Declarado", "TCO USD", "TCO Bs."]]
    for row in report.get("comparative_table", []):
        table_data.append(
            [
                str(row["rank_position"]),
                row["provider_name"][:32],
                "VÁLIDA" if row["status"] == "valid" else "DESCARTADA",
                f"${row['declared_total_usd']:,.2f}",
                f"${row['tco_usd']:,.2f}",
                f"{row['tco_ves']:,.2f}",
            ]
        )

    pdf_table = Table(table_data, repeatRows=1)
    pdf_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F172A")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
            ]
        )
    )
    story.append(pdf_table)
    story.append(Spacer(1, 12))

    verdicts = report.get("discard_verdicts", [])
    if verdicts:
        story.append(Paragraph("3. Dictamen de Descarte", styles["Heading2"]))
        for v in verdicts:
            reasons_txt = "<br/>".join(
                f"• <b>{r['title']}:</b> {r['detail']}" for r in v["reasons"]
            )
            story.append(
                Paragraph(
                    f"<b>{v['provider_name']}</b> ({v['proposal_id']})<br/>{reasons_txt}",
                    styles["Normal"],
                )
            )
            story.append(Spacer(1, 6))

    doc.build(story)
    return buf.getvalue()


class EvaluationManager:
    """Coordina proyectos, cargas cifradas, evaluaciones SSE y reportes."""

    def __init__(
        self,
        vault: VaultService,
        openrouter_client: OpenRouterClient | None = None,
    ) -> None:
        self.vault = vault
        self.openrouter_client = openrouter_client
        self.ingestor = MultimodalIngestor(
            vault=vault, openrouter_client=openrouter_client
        )
        self.financial_normalizer = FinancialNormalizer()
        self.projects: dict[str, ProjectRecord] = {}
        self.jobs: dict[str, EvaluationJob] = {}

    async def create_project(
        self,
        name: str,
        location: str = "Caracas",
        reference_budget_usd: Decimal | None = None,
        bcv_rate_usd_ves: Decimal | None = None,
        project_pdf_bytes: bytes | None = None,
        project_filename: str = "proyecto.pdf",
    ) -> ProjectRecord:
        project_id = uuid.uuid4().hex[:12]
        req: ProjectRequirement | None = None
        if project_pdf_bytes:
            req = await self.ingestor.ingest_project_pdf(
                project_pdf_bytes, filename=project_filename
            )

        record = ProjectRecord(
            project_id=project_id,
            name=name.strip() or (req.title if req else "Evaluación de Propuestas"),
            location=location.strip() or (req.location if req else "Caracas"),
            reference_budget_usd=reference_budget_usd,
            bcv_rate_usd_ves=bcv_rate_usd_ves,
            status="En recepción",
            created_at=_now_iso(),
            project_requirement=req,
        )
        self.projects[project_id] = record
        return record

    def add_proposal_files(
        self,
        project_id: str,
        files: list[tuple[str, bytes]],
    ) -> list[UploadedProposalRef]:
        project = self.projects.get(project_id)
        if project is None:
            raise KeyError(f"Proyecto no encontrado: {project_id}")

        added: list[UploadedProposalRef] = []
        for raw_name, data in files:
            safe_name = sanitize_filename(raw_name)
            ext = Path(safe_name).suffix.lower()
            if ext not in ALLOWED_EXTENSIONS:
                raise IngestionError(
                    f"Extensión no permitida en '{safe_name}'. Permitidas: {sorted(ALLOWED_EXTENSIONS)}"
                )
            if len(data) == 0:
                raise IngestionError(f"El archivo '{safe_name}' está vacío.")
            blob = self.vault.store_encrypted_file(
                data=data,
                category="uploads",
                original_filename=safe_name,
            )
            ref = UploadedProposalRef(
                filename=safe_name,
                vault_blob_path=blob.relative_path,
                sha256=blob.sha256_plaintext,
                size_bytes=blob.size_bytes,
            )
            project.uploaded_proposals.append(ref)
            added.append(ref)
        return added

    async def start_evaluation(
        self,
        project_id: str,
        enable_live_web: bool = False,
        use_llm_crosscheck: bool = False,
        bcv_rate_usd_ves: Decimal | None = None,
    ) -> EvaluationJob:
        project = self.projects.get(project_id)
        if project is None:
            raise KeyError(f"Proyecto no encontrado: {project_id}")
        if not project.uploaded_proposals:
            raise IngestionError("Debe cargar al menos una propuesta para evaluar.")

        evaluation_id = uuid.uuid4().hex[:16]
        if bcv_rate_usd_ves is not None:
            project.bcv_rate_usd_ves = bcv_rate_usd_ves
        project.status = "En evaluación"

        job = EvaluationJob(
            evaluation_id=evaluation_id,
            project_id=project_id,
            status="queued",
            enable_live_web=enable_live_web,
            use_llm_crosscheck=use_llm_crosscheck,
        )
        self.jobs[evaluation_id] = job
        project.evaluation_ids.append(evaluation_id)
        asyncio.create_task(self._run_job(job))
        return job

    def _emit_event(
        self,
        job: EvaluationJob,
        event_type: str,
        stage: str,
        message: str,
        level: str = "info",
        proposal_id: str | None = None,
        progress_pct: int = 0,
        details: dict[str, Any] | None = None,
    ) -> None:
        job._seq += 1
        payload: dict[str, Any] = {
            "seq": job._seq,
            "type": event_type,
            "stage": stage,
            "level": level,
            "message": message,
            "proposal_id": proposal_id,
            "progress_pct": progress_pct,
            "timestamp": _now_iso(),
            "details": details or {},
        }
        job.events.append(payload)
        for q in list(job.subscribers):
            q.put_nowait(payload)

    def _close_subscribers(self, job: EvaluationJob) -> None:
        job.done = True
        for q in list(job.subscribers):
            q.put_nowait(None)

    async def stream_events(self, evaluation_id: str) -> AsyncIterator[dict[str, Any]]:
        job = self.jobs.get(evaluation_id)
        if job is None:
            raise KeyError(f"Evaluación no encontrada: {evaluation_id}")

        queue: asyncio.Queue[dict[str, Any] | None] = asyncio.Queue()
        if not job.done:
            job.subscribers.append(queue)

        last_seq = 0
        try:
            for ev in list(job.events):
                last_seq = ev["seq"]
                yield ev
            if job.done:
                return
            while True:
                item = await queue.get()
                if item is None:
                    break
                if item["seq"] > last_seq:
                    last_seq = item["seq"]
                    yield item
        finally:
            if queue in job.subscribers:
                job.subscribers.remove(queue)

    def get_report(self, evaluation_id: str) -> dict[str, Any] | None:
        job = self.jobs.get(evaluation_id)
        if job is None:
            raise KeyError(f"Evaluación no encontrada: {evaluation_id}")
        if job._report_cache is not None:
            return job._report_cache
        if job.report_vault_path:
            raw = self.vault.load_encrypted_file(job.report_vault_path)
            job._report_cache = json.loads(raw.decode("utf-8"))
            return job._report_cache
        return None

    async def _run_job(self, job: EvaluationJob) -> None:
        project = self.projects[job.project_id]
        try:
            job.status = "running"
            self._emit_event(
                job,
                event_type="trace",
                stage="init",
                message=f"Iniciando auditoría segura (AES-256-GCM) de {len(project.uploaded_proposals)} propuestas.",
                progress_pct=5,
            )

            auditor = DeterministicAuditor(openrouter_client=self.openrouter_client)
            market_researcher = MarketPriceResearcher(
                vault=self.vault,
                enable_live_web=job.enable_live_web,
                max_concurrency=4,
            )
            ranker = ProposalRanker(
                auditor=auditor,
                market_researcher=market_researcher,
                financial_normalizer=self.financial_normalizer,
            )

            total = len(project.uploaded_proposals)
            bcv_rate = self.financial_normalizer.resolve_bcv_rate(
                project.bcv_rate_usd_ves
            )
            self._emit_event(
                job,
                event_type="trace",
                stage="project",
                message=f"Proyecto '{project.name}' ({project.location}) — Tasa BCV aplicada: Bs. {bcv_rate:.2f}/USD.",
                progress_pct=12,
            )

            evaluations: list[ProposalEvaluation] = []
            sem = asyncio.Semaphore(4)
            completed_count = 0

            async def _process_ref(ref: UploadedProposalRef) -> ProposalEvaluation:
                nonlocal completed_count
                async with sem:
                    raw_bytes = self.vault.load_encrypted_file(ref.vault_blob_path)
                    prop: IngestedProposal = await self.ingestor.ingest_proposal(
                        raw_bytes, filename=ref.filename
                    )

                    if prop.injection_report.auto_discard:
                        self._emit_event(
                            job,
                            event_type="trace",
                            stage="shield",
                            level="alert",
                            proposal_id=prop.proposal_id,
                            message=(
                                f"ALERTA Prompt Injection neutralizada en '{prop.filename}': "
                                "propuesta marcada para descarte automático."
                            ),
                            progress_pct=min(75, 18 + int((completed_count / total) * 55)),
                        )
                    else:
                        self._emit_event(
                            job,
                            event_type="trace",
                            stage="ingest",
                            proposal_id=prop.proposal_id,
                            message=(
                                f"Ingesta multimodal completada para '{prop.filename}' "
                                f"({len(prop.line_items)} ítems extraídos)."
                            ),
                            progress_pct=min(75, 18 + int((completed_count / total) * 55)),
                        )

                    financial = self.financial_normalizer.normalize_proposal(
                        prop,
                        project_location=project.location,
                        bcv_rate_usd_ves=bcv_rate,
                    )
                    market_refs = await market_researcher.research_proposal(prop)
                    extra = []
                    if job.use_llm_crosscheck:
                        extra = await auditor.cross_check_with_openrouter(prop)

                    ev = ranker.build_evaluation(
                        proposal=prop,
                        project=project.project_requirement,
                        market_refs=market_refs,
                        financial=financial,
                        extra_issues=extra,
                    )
                    completed_count += 1
                    pct = min(85, 20 + int((completed_count / total) * 65))
                    self._emit_event(
                        job,
                        event_type="trace",
                        stage="audit",
                        level="warning" if ev.status == "discarded" else "success",
                        proposal_id=prop.proposal_id,
                        message=(
                            f"Auditoría de {ev.provider_name}: "
                            + (
                                f"VÁLIDA (TCO ${ev.financial.tco_usd:,.2f})"
                                if ev.status == "valid"
                                else f"DESCARTADA ({len(ev.discard_reasons)} causa(s))"
                            )
                        ),
                        progress_pct=pct,
                    )
                    return ev

            evaluations = list(
                await asyncio.gather(*(_process_ref(r) for r in project.uploaded_proposals))
            )

            ranked = ranker.rank_evaluations(evaluations)
            self._emit_event(
                job,
                event_type="trace",
                stage="ranking",
                level="success",
                message="Ranking técnico-financiero completado (válidas ordenadas, descartadas al final).",
                progress_pct=94,
            )

            report = self._build_report_payload(project, job, ranked, bcv_rate)
            report["markdown_report"] = render_markdown_report(report)

            blob = self.vault.store_encrypted_file(
                data=json.dumps(report, ensure_ascii=False).encode("utf-8"),
                category="reports",
                original_filename=f"{job.evaluation_id}_report.json",
            )
            job.report_vault_path = blob.relative_path
            job._report_cache = report
            job.status = "completed"
            job.finished_at = _now_iso()
            project.status = "En revisión del comité"

            top_msg = (
                f"Recomendada #1: {report['recommended']['provider_name']} "
                f"(TCO ${report['recommended']['tco_usd']:,.2f})"
                if report.get("recommended")
                else "Sin propuestas válidas."
            )
            self._emit_event(
                job,
                event_type="complete",
                stage="complete",
                level="success",
                message=f"Evaluación finalizada. {top_msg}",
                progress_pct=100,
                details={
                    "evaluation_id": job.evaluation_id,
                    "report_url": f"/api/v1/reports/{job.evaluation_id}",
                },
            )
        except Exception as exc:
            job.status = "failed"
            job.error_message = str(exc)
            job.finished_at = _now_iso()
            project.status = "En recepción"
            self._emit_event(
                job,
                event_type="error",
                stage="error",
                level="alert",
                message=f"Error durante evaluación: {exc}",
                progress_pct=100,
            )
        finally:
            self._close_subscribers(job)

    def _build_report_payload(
        self,
        project: ProjectRecord,
        job: EvaluationJob,
        ranked: list[ProposalEvaluation],
        bcv_rate: Decimal,
    ) -> dict[str, Any]:
        valid_evals = [e for e in ranked if e.status == "valid"]
        discarded_evals = [e for e in ranked if e.status == "discarded"]

        recommended = None
        if valid_evals:
            top = valid_evals[0]
            recommended = {
                "proposal_id": top.proposal_id,
                "filename": top.filename,
                "provider_name": top.provider_name,
                "provider_rif": top.provider_rif,
                "provider_city": top.provider_city,
                "tco_usd": float(top.financial.tco_usd),
                "tco_ves": float(top.financial.tco_ves),
                "declared_total_usd": float(top.financial.declared_total_usd),
                "overall_score": top.technical_score.overall_score,
                "technical_score": top.technical_score.model_dump(),
                "dictamen_summary": top.dictamen_summary,
                "financial_steps": top.financial.steps,
            }

        comparative_table = []
        for ev in ranked:
            declared = float(ev.financial.declared_total_usd)
            tco = float(ev.financial.tco_usd)
            delta = round(tco - declared, 2)
            comparative_table.append(
                {
                    "rank_position": ev.rank_position,
                    "proposal_id": ev.proposal_id,
                    "filename": ev.filename,
                    "provider_name": ev.provider_name,
                    "provider_rif": ev.provider_rif,
                    "provider_city": ev.provider_city,
                    "status": ev.status,
                    "currency_original": ev.financial.currency_original,
                    "declared_total_usd": declared,
                    "validated_subtotal_usd": float(ev.financial.validated_subtotal_usd),
                    "shipping_freight_usd": float(ev.financial.shipping_freight_usd),
                    "installation_usd": float(ev.financial.installation_usd),
                    "hidden_surcharges_usd": float(ev.financial.hidden_surcharges_usd),
                    "optional_services_usd": float(ev.financial.optional_services_usd),
                    "taxes_usd": float(ev.financial.taxes_usd),
                    "tco_usd": tco,
                    "tco_ves": float(ev.financial.tco_ves),
                    "delta_vs_declared_usd": delta,
                    "overall_score": ev.technical_score.overall_score,
                    "technical_score": ev.technical_score.model_dump(),
                    "protection_type": ev.power.protection_type,
                    "steps": ev.financial.steps,
                    "market_references": [m.model_dump(mode="json") for m in ev.market_references],
                    "discard_reasons": [r.model_dump(mode="json") for r in ev.discard_reasons],
                    "dictamen_summary": ev.dictamen_summary,
                }
            )

        discard_verdicts = [
            {
                "rank_position": ev.rank_position,
                "proposal_id": ev.proposal_id,
                "filename": ev.filename,
                "provider_name": ev.provider_name,
                "reasons": [r.model_dump(mode="json") for r in ev.discard_reasons],
                "dictamen_summary": ev.dictamen_summary,
            }
            for ev in discarded_evals
        ]

        return {
            "evaluation_id": job.evaluation_id,
            "generated_at": _now_iso(),
            "bcv_rate_usd_ves": float(bcv_rate),
            "project": {
                "project_id": project.project_id,
                "name": project.name,
                "location": project.location,
                "reference_budget_usd": (
                    float(project.reference_budget_usd)
                    if project.reference_budget_usd is not None
                    else None
                ),
                "status": project.status,
            },
            "summary": {
                "total": len(ranked),
                "valid_count": len(valid_evals),
                "discarded_count": len(discarded_evals),
            },
            "recommended": recommended,
            "comparative_table": comparative_table,
            "discard_verdicts": discard_verdicts,
            "trace_events": job.events,
        }
