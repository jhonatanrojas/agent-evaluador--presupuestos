"""Gestor persistente y cifrado de proyectos, evaluaciones SSE, proveedores y bitácora."""

from __future__ import annotations

import asyncio
import json
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, AsyncIterator
from zoneinfo import ZoneInfo

from app.db.database import PlatformDatabase, _clean_field
from app.models.audit import ProposalEvaluation
from app.models.proposal import IngestedProposal, ProjectRequirement
from app.security.upload_guard import UploadSecurityError, validate_uploaded_file
from app.security.vault import VaultService, sanitize_filename
from app.services.agent_graph import ProposalAgentOrchestrator
from app.services.collusion_detector import analyze_batch_collusion
from app.services.deterministic_auditor import DeterministicAuditor
from app.services.exporter import export_report_markdown, export_report_pdf
from app.services.financial import FinancialNormalizer
from app.services.ingestor import ALLOWED_EXTENSIONS, IngestionError, MultimodalIngestor
from app.services.market_search import MarketPriceResearcher
from app.services.openrouter_client import OpenRouterClient
from app.services.openrouter_settings import resolve_effective_openrouter_config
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
    _task: asyncio.Task[Any] | None = field(default=None, repr=False)


class EvaluationManager:
    """Coordina proyectos persistentes, evaluaciones SSE, proveedores y auditoría."""

    def __init__(
        self,
        vault: VaultService,
        openrouter_client: OpenRouterClient | None = None,
        db: PlatformDatabase | None = None,
        auto_write_salida_path: Path | None = None,
    ) -> None:
        self.vault = vault
        self.openrouter_client = openrouter_client
        self.db = db or PlatformDatabase(
            db_path=vault.storage_dir.parent / "app.db",
            vault=vault,
        )
        self.auto_write_salida_path = (
            Path(auto_write_salida_path) if auto_write_salida_path is not None else None
        )
        self.ingestor = MultimodalIngestor(
            vault=vault, openrouter_client=openrouter_client
        )
        self.financial_normalizer = FinancialNormalizer()
        self.projects: dict[str, ProjectRecord] = {}
        self.jobs: dict[str, EvaluationJob] = {}
        self._active_tasks: set[asyncio.Task[Any]] = set()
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

        max_bytes = self.ingestor.settings.max_upload_size_mb * 1024 * 1024
        added: list[UploadedProposalRef] = []
        for raw_name, data in files:
            try:
                safe_name, _ = validate_uploaded_file(
                    data,
                    raw_name,
                    max_bytes=max_bytes,
                )
            except UploadSecurityError as exc:
                self.db.append_audit_log(
                    username=actor_username,
                    role=actor_role,
                    action="security.upload_blocked",
                    resource_type="proposal",
                    resource_id=sanitize_filename(raw_name),
                    details={"reason": str(exc), "project_id": project_id},
                )
                raise IngestionError(str(exc)) from exc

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
        task = asyncio.create_task(self._run_job(job))
        job._task = task
        self._active_tasks.add(task)
        task.add_done_callback(self._active_tasks.discard)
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
        if job is not None:
            if job._report_cache is not None:
                return job._report_cache
            if job.report_vault_path:
                raw = self.vault.load_encrypted_file(job.report_vault_path)
                job._report_cache = json.loads(raw.decode("utf-8"))
                return job._report_cache
            return None

        # Fallback a SQLite para informes persistidos cuando el job ya no está en memoria
        from sqlalchemy import select
        from app.db.database import EvaluationRow

        with self.db.session() as ses:
            row = ses.scalar(
                select(EvaluationRow).where(EvaluationRow.id == evaluation_id)
            )
            if row is None:
                raise KeyError(f"Evaluación no encontrada: {evaluation_id}")
            if not row.report_vault_path:
                return None
            raw = self.vault.load_encrypted_file(row.report_vault_path)
            return json.loads(raw.decode("utf-8"))

    def get_proposal_raw_file(
        self, evaluation_id: str, proposal_id: str
    ) -> tuple[str, bytes] | None:
        """Descifra el archivo original de una propuesta desde la bóveda AES-256-GCM."""
        job = self.jobs.get(evaluation_id)
        if job is None:
            return None
        project = self.projects.get(job.project_id)
        if project is None:
            return None
        for ref in project.uploaded_proposals:
            if Path(ref.filename).stem == proposal_id:
                return ref.filename, self.vault.load_encrypted_file(ref.vault_blob_path)
        return None

    async def _run_job(self, job: EvaluationJob) -> None:
        project = self.projects[job.project_id]
        t_start = time.perf_counter()
        try:
            job.status = "running"
            total = len(project.uploaded_proposals)
            self._emit_event(
                job,
                event_type="trace",
                stage="init",
                message=f"Iniciando auditoría segura (AES-256-GCM) de {total} propuestas.",
                progress_pct=5,
                details={"completed": 0, "total": total},
            )

            eff_cfg = resolve_effective_openrouter_config(self.db)
            auditor = DeterministicAuditor(openrouter_client=self.openrouter_client)
            market_researcher = MarketPriceResearcher(
                vault=self.vault,
                openrouter_client=self.openrouter_client,
                enable_live_web=job.enable_live_web,
                timeout_seconds=4.5,
                max_concurrency=5,
                market_region_mode=str(eff_cfg.get("market_region_mode") or "global_default"),
                include_ve_portals=bool(eff_cfg.get("include_ve_portals", False)),
                selected_ve_portals=list(eff_cfg.get("selected_ve_portals") or []),
                custom_market_domains=list(eff_cfg.get("custom_market_domains") or []),
                import_markup_pct=float(eff_cfg.get("import_markup_pct") or 0.0),
            )
            ranker = ProposalRanker(
                auditor=auditor,
                market_researcher=market_researcher,
                financial_normalizer=self.financial_normalizer,
            )

            bcv_rate = self.financial_normalizer.resolve_bcv_rate(
                project.bcv_rate_usd_ves
            )
            self._emit_event(
                job,
                event_type="trace",
                stage="project",
                message=f"Proyecto '{project.name}' ({project.location}) — Tasa BCV aplicada: Bs. {bcv_rate:.2f}/USD.",
                progress_pct=12,
                details={"completed": 0, "total": total},
            )

            sem = asyncio.Semaphore(4)
            completed_count = 0
            ingested_by_id: dict[str, IngestedProposal] = {}
            raw_files_by_id: dict[str, tuple[str, bytes]] = {}
            agent_states_by_id: dict[str, dict[str, Any]] = {}
            processed_timestamps: list[dict[str, str]] = []

            def _progress_for_stage(stage: str, done_n: int) -> int:
                base_map = {
                    "graph": 16,
                    "ingest": 18,
                    "shield": 20,
                    "tool_call": 22,
                    "ocr_reverify": 23,
                    "arithmetic": 24,
                    "hardware": 26,
                    "market": 28,
                    "financial": 30,
                }
                base = base_map.get(stage, 20)
                return min(86, base + int((done_n / max(1, total)) * 55))

            def _graph_event_callback(
                *,
                stage: str,
                message: str,
                level: str = "info",
                proposal_id: str | None = None,
                details: dict[str, Any] | None = None,
            ) -> None:
                merged_details = dict(details or {})
                merged_details.setdefault("completed", completed_count)
                merged_details.setdefault("total", total)
                self._emit_event(
                    job,
                    event_type="trace",
                    stage=stage,
                    level=level,
                    proposal_id=proposal_id,
                    message=message,
                    progress_pct=_progress_for_stage(stage, completed_count),
                    details=merged_details,
                )

            orchestrator = ProposalAgentOrchestrator(
                ingestor=self.ingestor,
                auditor=auditor,
                market_researcher=market_researcher,
                financial_normalizer=self.financial_normalizer,
                ranker=ranker,
                openrouter_client=self.openrouter_client,
                event_callback=_graph_event_callback,
            )

            from collections import Counter

            stem_counts = Counter(
                Path(r.filename).stem for r in project.uploaded_proposals
            )

            async def _process_ref(ref: UploadedProposalRef) -> ProposalEvaluation:
                nonlocal completed_count
                stem = Path(ref.filename).stem
                unique_id = (
                    f"{stem}_{Path(ref.filename).suffix.lstrip('.').lower()}"
                    if stem_counts[stem] > 1
                    else stem
                )
                try:
                    async with sem:
                        raw_bytes = self.vault.load_encrypted_file(ref.vault_blob_path)
                        state = await orchestrator.run_proposal(
                            raw_bytes=raw_bytes,
                            filename=ref.filename,
                            project=project.project_requirement,
                            project_location=project.location,
                            bcv_rate=bcv_rate,
                            enable_llm_tool_loop=job.use_llm_crosscheck,
                        )
                        assert state.proposal is not None
                        assert state.evaluation is not None
                        prop = state.proposal
                        ev = state.evaluation
                        if unique_id != prop.proposal_id:
                            prop = prop.model_copy(update={"proposal_id": unique_id})
                            ev = ev.model_copy(update={"proposal_id": unique_id})
                        ingested_by_id[prop.proposal_id] = prop
                        raw_files_by_id[prop.proposal_id] = (ref.filename, raw_bytes)
                        agent_states_by_id[prop.proposal_id] = {
                            "transitions": list(state.transitions),
                            "tool_calls": list(state.tool_calls_log),
                            "ocr_reverification_used": state.ocr_retries > 0,
                            "ocr_reverification_improved": state.ocr_reverification_improved,
                            "llm_tool_calls_count": state.llm_tool_calls_count,
                            "agent_reasoning": state.agent_reasoning,
                        }
                except Exception as exc:
                    from app.models.audit import (
                        ArithmeticCheckResult,
                        AuditIssue,
                        FinancialBreakdown,
                        HardwareCompatibilityResult,
                        PowerCapacityResult,
                        ScopeCheckResult,
                        TechnicalScoreBreakdown,
                    )

                    ev = ProposalEvaluation(
                        proposal_id=unique_id,
                        filename=ref.filename,
                        provider_name=unique_id,
                        status="discarded",
                        discard_reasons=[
                            AuditIssue(
                                code="incomplete_scope",
                                severity="discard",
                                title="Error procesando documento",
                                detail=f"No se pudo procesar '{ref.filename}': {str(exc)[:180]}",
                            )
                        ],
                        arithmetic=ArithmeticCheckResult(
                            passed=False,
                            sum_of_subtotals=Decimal("0.00"),
                            declared_total=None,
                            difference=Decimal("0.00"),
                        ),
                        scope=ScopeCheckResult(
                            passed=False,
                            missing_items=["Documento ilegible o corrupto"],
                        ),
                        hardware=HardwareCompatibilityResult(passed=False),
                        power=PowerCapacityResult(passed=False, estimated_pc_watts=0),
                        financial=FinancialBreakdown(
                            currency_original="USD",
                            bcv_rate_usd_ves=bcv_rate,
                            declared_total_usd=Decimal("0.00"),
                            validated_subtotal_usd=Decimal("0.00"),
                            tco_usd=Decimal("0.00"),
                            tco_ves=Decimal("0.00"),
                        ),
                        technical_score=TechnicalScoreBreakdown(),
                        dictamen_summary=f"DESCARTADA: error procesando {ref.filename}.",
                    )
                    self._emit_event(
                        job,
                        event_type="trace",
                        stage="audit",
                        level="alert",
                        proposal_id=unique_id,
                        message=f"Fallo aislado procesando '{ref.filename}': marcada como descartada ({type(exc).__name__}).",
                        progress_pct=_progress_for_stage("audit", completed_count),
                    )

                completed_count += 1
                processed_timestamps.append({"archivo": ref.filename, "hora": _now_iso()})
                pct = min(88, 30 + int((completed_count / max(1, total)) * 58))
                self._emit_event(
                    job,
                    event_type="trace",
                    stage="audit",
                    level="warning" if ev.status == "discarded" else "success",
                    proposal_id=ev.proposal_id,
                    message=(
                        f"Auditoría de {ev.provider_name}: "
                        + (
                            f"VÁLIDA (TCO ${ev.financial.tco_usd:,.2f})"
                            if ev.status == "valid"
                            else f"DESCARTADA ({len(ev.discard_reasons)} causa(s))"
                        )
                    ),
                    progress_pct=pct,
                    details={"completed": completed_count, "total": total},
                )
                return ev

            evaluations = list(
                await asyncio.gather(*(_process_ref(r) for r in project.uploaded_proposals))
            )

            ranked = ranker.rank_evaluations(evaluations)
            if (
                (job.enable_live_web or job.use_llm_crosscheck)
                and self.openrouter_client is not None
                and self.openrouter_client.is_configured()
            ):
                valid_evs = [ev for ev in ranked if ev.status == "valid"]
                discarded_evs = [ev for ev in ranked if ev.status != "valid"]
                if len(valid_evs) >= 2:
                    refined_valid = await ranker.refine_valid_order_with_llm(
                        valid=valid_evs,
                        project=project.project_requirement,
                        openrouter_client=self.openrouter_client,
                    )
                    ranked = ranker.finalize_ranked_order(
                        refined_valid, discarded_evs
                    )
            self._emit_event(
                job,
                event_type="trace",
                stage="ranking",
                level="success",
                message="Ranking técnico-financiero completado (válidas ordenadas, descartadas al final).",
                progress_pct=94,
                details={"completed": total, "total": total},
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

            duration_seconds = time.perf_counter() - t_start
            job.finished_at = _now_iso()

            report = self._build_report_payload(
                project,
                job,
                ranked,
                bcv_rate,
                provider_records,
                ingested_by_id=ingested_by_id,
                raw_files_by_id=raw_files_by_id,
                duration_seconds=duration_seconds,
                processed_timestamps=processed_timestamps,
                agent_states_by_id=agent_states_by_id,
            )
            report["markdown_report"] = export_report_markdown(report)

            if self.auto_write_salida_path is not None:
                from app.services.batch_runner import build_salida_json_from_report

                salida_payload, salida_errors = build_salida_json_from_report(
                    report,
                    job=job,
                    repo_dir=self.auto_write_salida_path.parent,
                )
                if not salida_errors:
                    out_path = Path(self.auto_write_salida_path)
                    out_path.parent.mkdir(parents=True, exist_ok=True)
                    tmp_out = out_path.with_suffix(out_path.suffix + ".tmp")
                    tmp_out.write_text(
                        json.dumps(salida_payload, indent=2, ensure_ascii=False) + "\n",
                        encoding="utf-8",
                    )
                    tmp_out.replace(out_path)
                    report["salida_json_auto_saved"] = True
                    self._emit_event(
                        job,
                        event_type="trace",
                        stage="export",
                        level="success",
                        message=f"Archivo salida.json exportado automáticamente en '{out_path.name}'.",
                        progress_pct=98,
                    )

            blob = self.vault.store_encrypted_file(
                data=json.dumps(report, ensure_ascii=False).encode("utf-8"),
                category="reports",
                original_filename=f"{job.evaluation_id}_report.json",
            )
            job.report_vault_path = blob.relative_path
            job._report_cache = report
            job.status = "completed"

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
                    "duration_seconds": round(duration_seconds, 2),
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
                message=f"Evaluación finalizada en {duration_seconds:.1f}s. {top_msg}",
                progress_pct=100,
                details={
                    "evaluation_id": job.evaluation_id,
                    "report_url": f"/api/v1/reports/{job.evaluation_id}",
                    "duration_seconds": round(duration_seconds, 2),
                    "completed": total,
                    "total": total,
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
        ingested_by_id: dict[str, IngestedProposal] | None = None,
        raw_files_by_id: dict[str, tuple[str, bytes]] | None = None,
        duration_seconds: float | None = None,
        processed_timestamps: list[dict[str, str]] | None = None,
        agent_states_by_id: dict[str, dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        valid_evals = [e for e in ranked if e.status == "valid"]
        discarded_evals = [e for e in ranked if e.status == "discarded"]
        prov_map = provider_records or {}
        ing_map = ingested_by_id or {}
        agent_map = agent_states_by_id or {}

        recommended = None
        if valid_evals:
            top = valid_evals[0]
            top_prop = ing_map.get(top.proposal_id)
            top_fmt = (
                top_prop.source_format
                if top_prop
                else Path(top.filename).suffix.lstrip(".").lower()
            )
            recommended = {
                "proposal_id": top.proposal_id,
                "filename": top.filename,
                "source_format": top_fmt,
                "provider_name": _clean_field(top.provider_name) or top.proposal_id,
                "provider_rif": _clean_field(top.provider_rif),
                "provider_city": _clean_field(top.provider_city),
                "warranty": _clean_field(top_prop.warranty) if top_prop else "",
                "protection_type": top.power.protection_type,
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
            prop = ing_map.get(ev.proposal_id)
            src_fmt = (
                prop.source_format
                if prop
                else Path(ev.filename).suffix.lstrip(".").lower()
            )
            serialized_items: list[dict[str, Any]] = []
            if prop:
                for it in prop.line_items:
                    comp_sub = (
                        it.computed_subtotal
                        if it.computed_subtotal is not None
                        else (it.quantity * it.unit_price)
                    )
                    arith_ok = True
                    if it.declared_subtotal is not None:
                        arith_ok = abs(comp_sub - it.declared_subtotal) <= Decimal("0.02")
                    serialized_items.append(
                        {
                            "item_name": it.item_name,
                            "specification": it.specification,
                            "quantity": float(it.quantity),
                            "unit_price": float(it.unit_price),
                            "declared_subtotal": (
                                float(it.declared_subtotal)
                                if it.declared_subtotal is not None
                                else None
                            ),
                            "computed_subtotal": float(comp_sub),
                            "currency": it.currency,
                            "arithmetic_ok": arith_ok,
                        }
                    )

            inj_payload = None
            if prop:
                inj_payload = {
                    "detected": prop.injection_report.detected,
                    "auto_discard": prop.injection_report.auto_discard,
                    "severity": prop.injection_report.severity,
                    "findings": [
                        f.model_dump(mode="json")
                        for f in prop.injection_report.findings
                    ],
                    "hidden_text_segments": list(
                        prop.injection_report.hidden_text_segments
                    ),
                }

            comparative_table.append(
                {
                    "rank_position": ev.rank_position,
                    "proposal_id": ev.proposal_id,
                    "filename": ev.filename,
                    "source_format": src_fmt,
                    "provider_name": _clean_field(ev.provider_name) or ev.proposal_id,
                    "provider_rif": _clean_field(ev.provider_rif),
                    "provider_city": _clean_field(ev.provider_city),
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
                    "warranty": _clean_field(prop.warranty) if prop else "",
                    "payment_terms": _clean_field(prop.payment_terms) if prop else "",
                    "notes": _clean_field(prop.notes) if prop else "",
                    "line_items": serialized_items,
                    "arithmetic": ev.arithmetic.model_dump(mode="json"),
                    "hardware": ev.hardware.model_dump(mode="json"),
                    "power": ev.power.model_dump(mode="json"),
                    "scope": ev.scope.model_dump(mode="json"),
                    "warnings": [w.model_dump(mode="json") for w in ev.warnings],
                    "injection_report": inj_payload,
                    "steps": ev.financial.steps,
                    "market_references": [m.model_dump(mode="json") for m in ev.market_references],
                    "discard_reasons": [r.model_dump(mode="json") for r in ev.discard_reasons],
                    "dictamen_summary": ev.dictamen_summary,
                    "agent_graph": agent_map.get(ev.proposal_id, {}),
                }
            )

        discard_verdicts = [
            {
                "rank_position": ev.rank_position,
                "proposal_id": ev.proposal_id,
                "filename": ev.filename,
                "provider_name": _clean_field(ev.provider_name) or ev.proposal_id,
                "reasons": [r.model_dump(mode="json") for r in ev.discard_reasons],
                "dictamen_summary": ev.dictamen_summary,
            }
            for ev in discarded_evals
        ]

        collusion_analysis = analyze_batch_collusion(
            ingested_by_id=ing_map,
            raw_files_by_id=raw_files_by_id or {},
            comparative_rows=comparative_table,
        )

        return {
            "evaluation_id": job.evaluation_id,
            "generated_at": _now_iso(),
            "started_at": job.created_at,
            "finished_at": job.finished_at or _now_iso(),
            "duration_seconds": (
                round(duration_seconds, 2) if duration_seconds is not None else None
            ),
            "enable_live_web": job.enable_live_web,
            "processed_timestamps": processed_timestamps or [],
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
            "collusion_analysis": collusion_analysis,
            "trace_events": job.events,
        }
