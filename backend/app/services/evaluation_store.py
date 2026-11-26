"""Gestor persistente y cifrado de proyectos, evaluaciones SSE, proveedores y bitácora."""

from __future__ import annotations

import asyncio
import json
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, AsyncIterator
from zoneinfo import ZoneInfo

from app.db.database import PlatformDatabase
from app.models.audit import ProposalEvaluation
from app.models.proposal import IngestedProposal, ProjectRequirement
from app.security.vault import VaultService, sanitize_filename
from app.services.deterministic_auditor import DeterministicAuditor
from app.services.exporter import export_report_markdown, export_report_pdf
from app.services.financial import FinancialNormalizer
from app.services.ingestor import ALLOWED_EXTENSIONS, IngestionError, MultimodalIngestor
from app.services.market_search import MarketPriceResearcher
from app.services.openrouter_client import OpenRouterClient
from app.services.ranker import ProposalRanker

CARACAS_TZ = ZoneInfo("America/Caracas")
PROJECT_STATES = (
    "En recepción",
    "En evaluación",
    "En revisión del comité",
    "Adjudicado",
    "Cerrado",
)


def _now_iso() -> str:
    return datetime.now(CARACAS_TZ).replace(microsecond=0).isoformat()


def render_markdown_report(report: dict[str, Any]) -> str:
    """Compatibilidad con exportador Markdown."""
    return export_report_markdown(report)


def render_pdf_report(report: dict[str, Any]) -> bytes:
    """Compatibilidad con exportador PDF."""
    return export_report_pdf(report)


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
    created_by: str = "system"
    adjudicated_proposal_id: str | None = None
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


class EvaluationManager:
    """Coordina proyectos persistentes, evaluaciones SSE, proveedores y auditoría."""

    def __init__(
        self,
        vault: VaultService,
        openrouter_client: OpenRouterClient | None = None,
        db: PlatformDatabase | None = None,
    ) -> None:
        self.vault = vault
        self.openrouter_client = openrouter_client
        self.db = db or PlatformDatabase(
            db_path=vault.storage_dir.parent / "app.db",
            vault=vault,
        )
        self.ingestor = MultimodalIngestor(
            vault=vault, openrouter_client=openrouter_client
        )
        self.financial_normalizer = FinancialNormalizer()
        self.projects: dict[str, ProjectRecord] = {}
        self.jobs: dict[str, EvaluationJob] = {}
        self._load_persisted_state()

    def _load_persisted_state(self) -> None:
        """Recarga proyectos, cargas y evaluaciones previas desde SQLite."""
        for p in self.db.load_all_projects():
            req_dict = p.get("requirement")
            req = (
                ProjectRequirement.model_validate(req_dict)
                if isinstance(req_dict, dict)
                else None
            )
            uploads = [
                UploadedProposalRef(
                    filename=u["filename"],
                    vault_blob_path=u["vault_blob_path"],
                    sha256=u["sha256"],
                    size_bytes=u["size_bytes"],
                )
                for u in p.get("uploads", [])
            ]
            eval_ids: list[str] = []
            for ev in p.get("evaluations", []):
                ev_id = ev["evaluation_id"]
                eval_ids.append(ev_id)
                self.jobs[ev_id] = EvaluationJob(
                    evaluation_id=ev_id,
                    project_id=p["project_id"],
                    status=ev["status"],
                    created_at=ev["created_at"],
                    finished_at=ev["finished_at"],
                    done=ev["status"] in {"completed", "failed"},
                    report_vault_path=ev["report_vault_path"],
                )

            self.projects[p["project_id"]] = ProjectRecord(
                project_id=p["project_id"],
                name=p["name"],
                location=p["location"],
                reference_budget_usd=(
                    Decimal(p["reference_budget_usd"])
                    if p.get("reference_budget_usd")
                    else None
                ),
                bcv_rate_usd_ves=(
                    Decimal(p["bcv_rate_usd_ves"])
                    if p.get("bcv_rate_usd_ves")
                    else None
                ),
                status=p["status"],
                created_at=p["created_at"],
                created_by=p.get("created_by", "system"),
                adjudicated_proposal_id=p.get("adjudicated_proposal_id"),
                project_requirement=req,
                uploaded_proposals=uploads,
                evaluation_ids=eval_ids,
            )

    async def create_project(
        self,
        name: str,
        location: str = "Caracas",
        reference_budget_usd: Decimal | None = None,
        bcv_rate_usd_ves: Decimal | None = None,
        project_pdf_bytes: bytes | None = None,
        project_filename: str = "proyecto.pdf",
        actor_username: str = "system_demo",
        actor_role: str = "aprobador",
    ) -> ProjectRecord:
        project_id = uuid.uuid4().hex[:12]
        req: ProjectRequirement | None = None
        if project_pdf_bytes:
            req = await self.ingestor.ingest_project_pdf(
                project_pdf_bytes, filename=project_filename
            )

        created_at = _now_iso()
        final_name = name.strip() or (req.title if req else "Evaluación de Propuestas")
        final_location = location.strip() or (req.location if req else "Caracas")

        record = ProjectRecord(
            project_id=project_id,
            name=final_name,
            location=final_location,
            reference_budget_usd=reference_budget_usd,
            bcv_rate_usd_ves=bcv_rate_usd_ves,
            status="En recepción",
            created_at=created_at,
            created_by=actor_username,
            project_requirement=req,
        )
        self.projects[project_id] = record
        self.db.save_project(
            project_id=project_id,
            name=final_name,
            location=final_location,
            reference_budget_usd=(
                str(reference_budget_usd) if reference_budget_usd is not None else None
            ),
            bcv_rate_usd_ves=(
                str(bcv_rate_usd_ves) if bcv_rate_usd_ves is not None else None
            ),
            status="En recepción",
            created_by=actor_username,
            created_at=created_at,
            requirement_dict=req.model_dump(mode="json") if req else None,
        )
        self.db.append_audit_log(
            username=actor_username,
            role=actor_role,
            action="project.create",
            resource_type="project",
            resource_id=project_id,
            details={"name": final_name, "location": final_location},
        )
        return record

    def add_proposal_files(
        self,
        project_id: str,
        files: list[tuple[str, bytes]],
        actor_username: str = "system_demo",
        actor_role: str = "cargador",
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
            self.db.add_upload(
                project_id=project_id,
                filename=safe_name,
                vault_blob_path=blob.relative_path,
                sha256=blob.sha256_plaintext,
                size_bytes=blob.size_bytes,
            )
            added.append(ref)

        self.db.append_audit_log(
            username=actor_username,
            role=actor_role,
            action="proposals.upload",
            resource_type="project",
            resource_id=project_id,
            details={"files": [a.filename for a in added]},
        )
        return added

    async def start_evaluation(
        self,
        project_id: str,
        enable_live_web: bool = False,
        use_llm_crosscheck: bool = False,
        bcv_rate_usd_ves: Decimal | None = None,
        actor_username: str = "system_demo",
        actor_role: str = "evaluador",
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

        self.db.update_project_status(
            project_id=project_id,
            status="En evaluación",
            bcv_rate_usd_ves=(
                str(project.bcv_rate_usd_ves)
                if project.bcv_rate_usd_ves is not None
                else None
            ),
        )

        job = EvaluationJob(
            evaluation_id=evaluation_id,
            project_id=project_id,
            status="queued",
            enable_live_web=enable_live_web,
            use_llm_crosscheck=use_llm_crosscheck,
        )
        self.jobs[evaluation_id] = job
        project.evaluation_ids.append(evaluation_id)
        self.db.save_evaluation(
            evaluation_id=evaluation_id,
            project_id=project_id,
            status="queued",
            created_at=job.created_at,
        )
        self.db.append_audit_log(
            username=actor_username,
            role=actor_role,
            action="evaluation.start",
            resource_type="evaluation",
            resource_id=evaluation_id,
            details={"project_id": project_id, "proposals_count": len(project.uploaded_proposals)},
        )
        asyncio.create_task(self._run_job(job))
        return job

    def transition_project_status(
        self,
        project_id: str,
        new_status: str,
        actor_username: str,
        actor_role: str,
        adjudicated_proposal_id: str | None = None,
        reason: str = "",
    ) -> ProjectRecord:
        project = self.projects.get(project_id)
        if project is None:
            raise KeyError(f"Proyecto no encontrado: {project_id}")
        if new_status not in PROJECT_STATES:
            raise ValueError(
                f"Estado inválido '{new_status}'. Estados válidos: {PROJECT_STATES}"
            )
        prev_status = project.status
        project.status = new_status
        if adjudicated_proposal_id:
            project.adjudicated_proposal_id = adjudicated_proposal_id

        self.db.update_project_status(
            project_id=project_id,
            status=new_status,
            adjudicated_proposal_id=project.adjudicated_proposal_id,
        )
        self.db.append_audit_log(
            username=actor_username,
            role=actor_role,
            action="project.status_change",
            resource_type="project",
            resource_id=project_id,
            details={
                "from": prev_status,
                "to": new_status,
                "adjudicated_proposal_id": adjudicated_proposal_id,
                "reason": reason,
            },
        )
        return project

    def add_human_review(
        self,
        evaluation_id: str,
        proposal_id: str,
        decision: str,
        notes: str,
        actor_username: str,
        actor_role: str,
    ) -> dict[str, Any]:
        job = self.jobs.get(evaluation_id)
        if job is None:
            raise KeyError(f"Evaluación no encontrada: {evaluation_id}")
        review = self.db.add_human_review(
            evaluation_id=evaluation_id,
            project_id=job.project_id,
            proposal_id=proposal_id,
            decision=decision,
            notes=notes,
            reviewer_username=actor_username,
            reviewer_role=actor_role,
        )
        self.db.append_audit_log(
            username=actor_username,
            role=actor_role,
            action="review.create",
            resource_type="evaluation",
            resource_id=evaluation_id,
            details={
                "review_id": review["review_id"],
                "proposal_id": proposal_id,
                "decision": decision,
            },
        )
        return review

    def list_human_reviews(self, evaluation_id: str) -> list[dict[str, Any]]:
        if evaluation_id not in self.jobs:
            raise KeyError(f"Evaluación no encontrada: {evaluation_id}")
        return self.db.list_human_reviews(evaluation_id)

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
                try:
                    item = await asyncio.wait_for(queue.get(), timeout=2.0)
                except asyncio.TimeoutError:
                    if job.done:
                        break
                    yield {"type": "ping", "seq": 0}
                    continue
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

            sem = asyncio.Semaphore(4)
            completed_count = 0
            ingested_by_id: dict[str, IngestedProposal] = {}

            async def _process_ref(ref: UploadedProposalRef) -> ProposalEvaluation:
                nonlocal completed_count
                async with sem:
                    raw_bytes = self.vault.load_encrypted_file(ref.vault_blob_path)
                    prop: IngestedProposal = await self.ingestor.ingest_proposal(
                        raw_bytes, filename=ref.filename
                    )
                    ingested_by_id[prop.proposal_id] = prop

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
                progress_pct=92,
            )

            # Registrar proveedores y generar alertas de antecedentes
            provider_records: dict[str, dict[str, Any]] = {}
            for ev in ranked:
                prop = ingested_by_id.get(ev.proposal_id)
                contact = prop.provider_contact if prop else ""
                prov_data = self.db.record_provider_participation(
                    name=ev.provider_name,
                    rif=ev.provider_rif,
                    city=ev.provider_city,
                    contact=contact,
                    project_id=project.project_id,
                    evaluation_id=job.evaluation_id,
                    proposal_id=ev.proposal_id,
                    status=ev.status,
                    tco_usd=str(ev.financial.tco_usd),
                    discard_codes=[r.code for r in ev.discard_reasons],
                )
                provider_records[ev.proposal_id] = prov_data

            project.status = "En revisión del comité"
            self.db.update_project_status(
                project_id=project.project_id,
                status="En revisión del comité",
            )

            report = self._build_report_payload(
                project, job, ranked, bcv_rate, provider_records
            )
            report["markdown_report"] = export_report_markdown(report)

            blob = self.vault.store_encrypted_file(
                data=json.dumps(report, ensure_ascii=False).encode("utf-8"),
                category="reports",
                original_filename=f"{job.evaluation_id}_report.json",
            )
            job.report_vault_path = blob.relative_path
            job._report_cache = report
            job.status = "completed"
            job.finished_at = _now_iso()

            rec_id = report["recommended"]["proposal_id"] if report.get("recommended") else None
            self.db.finish_evaluation(
                evaluation_id=job.evaluation_id,
                status="completed",
                report_vault_path=blob.relative_path,
                recommended_proposal_id=rec_id,
                valid_count=report["summary"]["valid_count"],
                discarded_count=report["summary"]["discarded_count"],
                bcv_rate_usd_ves=str(bcv_rate),
                finished_at=job.finished_at,
            )
            self.db.append_audit_log(
                username="agente_ia",
                role="sistema",
                action="evaluation.complete",
                resource_type="evaluation",
                resource_id=job.evaluation_id,
                details={
                    "project_id": project.project_id,
                    "valid_count": report["summary"]["valid_count"],
                    "discarded_count": report["summary"]["discarded_count"],
                    "recommended": rec_id,
                },
            )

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
            self.db.update_project_status(project.project_id, "En recepción")
            self.db.finish_evaluation(
                evaluation_id=job.evaluation_id,
                status="failed",
                report_vault_path=None,
                recommended_proposal_id=None,
                valid_count=0,
                discarded_count=0,
                bcv_rate_usd_ves=None,
                finished_at=job.finished_at,
            )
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
        provider_records: dict[str, dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        valid_evals = [e for e in ranked if e.status == "valid"]
        discarded_evals = [e for e in ranked if e.status == "discarded"]
        prov_map = provider_records or {}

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
            prov_info = prov_map.get(ev.proposal_id, {})
            comparative_table.append(
                {
                    "rank_position": ev.rank_position,
                    "proposal_id": ev.proposal_id,
                    "filename": ev.filename,
                    "provider_name": ev.provider_name,
                    "provider_rif": ev.provider_rif,
                    "provider_city": ev.provider_city,
                    "provider_id": prov_info.get("provider_id"),
                    "provider_alerts": prov_info.get("alerts", []),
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
                "adjudicated_proposal_id": project.adjudicated_proposal_id,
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
