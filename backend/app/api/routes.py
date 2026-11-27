"""Rutas REST y SSE (v1) para proyectos, RBAC, proveedores, exportes y RAG."""

from __future__ import annotations

import hashlib
import json
from decimal import Decimal, InvalidOperation
from typing import Any, Literal

from fastapi import APIRouter, File, Form, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import JSONResponse, Response, StreamingResponse
from pydantic import ConfigDict

from app.config import get_settings
from app.models.proposal import StrictModel
from app.security.auth_rbac import (
    AUTH_COOKIE_NAME,
    ROLE_LABELS,
    authenticate_user,
    create_access_token,
    resolve_request_user,
)
from app.security.document_signer import (
    build_document_seal,
    verify_ed25519_signature,
    verify_uploaded_pdf_against_registry,
)
from app.security.upload_guard import UploadSecurityError, validate_uploaded_file
from app.services.architecture_telemetry import build_architecture_live_payload
from app.services.context_analyzer import analyze_project_context_pdf
from app.services.dashboard_metrics import build_dashboard_summary
from app.services.evaluation_store import EvaluationManager
from app.services.financial import fetch_live_bcv_rate
from app.services.forensic_xray import extract_xray_analysis, render_proposal_preview
from app.services.exporter import (
    export_adjudication_oficio_pdf,
    export_report_csv,
    export_report_markdown,
    export_report_pdf,
    export_report_xlsx,
)
from app.services.ingestor import IngestionError
from app.services.openrouter_settings import (
    DEFAULT_MARKET_REGION_MODE,
    OPENROUTER_SETTING_KEY,
    VE_MARKET_PORTAL_PRESETS,
    apply_openrouter_config_to_app,
    build_openrouter_client_from_config,
    build_public_openrouter_config,
    normalize_and_validate_market_domains,
    resolve_effective_openrouter_config,
    resolve_market_sources_config,
)
from app.services.verdict_tts import (
    VerdictTTSError,
    build_verdict_script,
    synthesize_spanish_mp3,
)

api_router = APIRouter(prefix="/api/v1", tags=["evaluations"])


class LoginRequest(StrictModel):
    username: str
    password: str


class ProjectStatusUpdateRequest(StrictModel):
    status: Literal[
        "En recepción",
        "En evaluación",
        "En revisión del comité",
        "Adjudicado",
        "Cerrado",
    ]
    adjudicated_proposal_id: str | None = None
    reason: str = ""


class HumanReviewRequest(StrictModel):
    proposal_id: str
    decision: Literal["Confirmar", "Observar", "Ajustar", "Rechazar"]
    notes: str = ""


class ProviderCreateRequest(StrictModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str
    rif: str = ""
    city: str = ""
    contact: str = ""


class ProviderUpdateRequest(StrictModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str | None = None
    rif: str | None = None
    city: str | None = None
    contact: str | None = None


class RagChatRequest(StrictModel):
    question: str


def _manager(request: Request) -> EvaluationManager:
    return request.app.state.evaluation_manager


def _validate_upload_or_400(
    mgr: EvaluationManager,
    user: Any,
    raw_bytes: bytes,
    filename: str,
    content_type: str | None,
    resource_type: str,
    *,
    require_pdf: bool = False,
    project_id: str | None = None,
    max_bytes: int | None = None,
) -> str:
    """Valida firma mágica, tipo MIME y ausencia de código ejecutable antes de almacenar en bóveda."""
    effective_max_bytes = (
        max_bytes if max_bytes is not None else get_settings().max_upload_size_mb * 1024 * 1024
    )
    try:
        safe_name, _ = validate_uploaded_file(
            raw_bytes,
            filename,
            content_type=content_type,
            max_bytes=effective_max_bytes,
            require_pdf=require_pdf,
        )
        return safe_name
    except UploadSecurityError as exc:
        details: dict[str, Any] = {"reason": str(exc)}
        if project_id:
            details["project_id"] = project_id
        mgr.db.append_audit_log(
            username=user.username,
            role=user.role,
            action="security.upload_blocked",
            resource_type=resource_type,
            resource_id=filename,
            details=details,
        )
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def _parse_optional_decimal(raw: str | None) -> Decimal | None:
    if raw is None or not str(raw).strip():
        return None
    try:
        val = Decimal(str(raw).strip())
        return val if val > Decimal("0") else None
    except InvalidOperation as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Valor numérico inválido: {raw!r}",
        ) from exc


# --- Autenticación y RBAC ---
@api_router.post("/auth/login")
async def login(request: Request, response: Response, body: LoginRequest) -> dict[str, Any]:
    mgr = _manager(request)
    user = authenticate_user(mgr.db, body.username, body.password)
    if user is None:
        mgr.db.append_audit_log(
            username=body.username,
            role="anonymous",
            action="auth.login_failed",
            resource_type="auth",
            resource_id=body.username,
            details={},
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Usuario o contraseña incorrectos.",
        )

    token = create_access_token(
        username=user.username,
        full_name=user.full_name,
        role=user.role,
        secret_key=request.app.state.jwt_secret,
    )
    is_https = (
        request.url.scheme == "https"
        or request.headers.get("x-forwarded-proto", "").lower() == "https"
    )
    response.set_cookie(
        key=AUTH_COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        secure=is_https,
        path="/api/v1",
        max_age=480 * 60,
    )
    mgr.db.append_audit_log(
        username=user.username,
        role=user.role,
        action="auth.login",
        resource_type="auth",
        resource_id=user.username,
        details={"role": user.role},
    )
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "username": user.username,
            "full_name": user.full_name,
            "role": user.role,
            "role_label": ROLE_LABELS.get(user.role, user.role),
        },
    }


@api_router.post("/auth/logout")
async def logout(response: Response) -> dict[str, str]:
    response.delete_cookie(key=AUTH_COOKIE_NAME, path="/api/v1")
    return {"status": "ok"}


@api_router.get("/auth/me")
async def auth_me(request: Request) -> dict[str, Any]:
    user = resolve_request_user(request, require_auth=True)
    return {
        "username": user.username,
        "full_name": user.full_name,
        "role": user.role,
        "role_label": ROLE_LABELS.get(user.role, user.role),
    }


# --- Proyectos y Estados ---
@api_router.post("/projects/analyze-context")
async def analyze_project_context(
    request: Request,
    project_file: UploadFile = File(...),
) -> dict[str, Any]:
    """Analiza y resume el PDF de contexto (TdR) con límite de peso y fallback no bloqueante."""
    user = resolve_request_user(
        request, required_roles=("cargador", "evaluador", "aprobador"), require_auth=True
    )
    mgr = _manager(request)
    cfg = get_settings()
    max_bytes = cfg.max_context_pdf_size_mb * 1024 * 1024
    raw_bytes = await project_file.read()
    safe_name = _validate_upload_or_400(
        mgr,
        user,
        raw_bytes,
        project_file.filename or "proyecto.pdf",
        project_file.content_type,
        "context_pdf",
        require_pdf=True,
        max_bytes=max_bytes,
    )
    return await analyze_project_context_pdf(
        raw_bytes,
        safe_name,
        content_type=project_file.content_type,
        max_bytes=max_bytes,
        max_llm_chars=cfg.max_context_llm_chars,
        openrouter_client=mgr.openrouter_client,
    )


@api_router.post("/projects", status_code=status.HTTP_201_CREATED)
async def create_project(
    request: Request,
    name: str = Form("Dotación de Laboratorio"),
    location: str = Form("Caracas"),
    reference_budget_usd: str | None = Form(None),
    bcv_rate_usd_ves: str | None = Form(None),
    project_file: UploadFile | None = File(None),
) -> dict[str, Any]:
    user = resolve_request_user(
        request, required_roles=("cargador", "evaluador", "aprobador"), require_auth=True
    )
    mgr = _manager(request)
    pdf_bytes = await project_file.read() if project_file is not None else None
    pdf_name = project_file.filename if project_file is not None else "proyecto.pdf"

    if pdf_bytes is not None:
        pdf_name = _validate_upload_or_400(
            mgr,
            user,
            pdf_bytes,
            pdf_name or "proyecto.pdf",
            project_file.content_type if project_file else None,
            "project",
            require_pdf=True,
        )

    try:
        record = await mgr.create_project(
            name=name,
            location=location,
            reference_budget_usd=_parse_optional_decimal(reference_budget_usd),
            bcv_rate_usd_ves=_parse_optional_decimal(bcv_rate_usd_ves),
            project_pdf_bytes=pdf_bytes,
            project_filename=pdf_name or "proyecto.pdf",
            actor_username=user.username,
            actor_role=user.role,
        )
    except IngestionError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return {
        "project_id": record.project_id,
        "name": record.name,
        "location": record.location,
        "reference_budget_usd": (
            float(record.reference_budget_usd)
            if record.reference_budget_usd is not None
            else None
        ),
        "bcv_rate_usd_ves": (
            float(record.bcv_rate_usd_ves)
            if record.bcv_rate_usd_ves is not None
            else None
        ),
        "status": record.status,
        "created_at": record.created_at,
    }


@api_router.get("/projects")
async def list_projects(request: Request) -> dict[str, Any]:
    resolve_request_user(request, require_auth=True)
    mgr = _manager(request)
    items = []
    for p in reversed(list(mgr.projects.values())):
        latest_eval_id = p.evaluation_ids[-1] if p.evaluation_ids else None
        latest_report = mgr.get_report(latest_eval_id) if latest_eval_id else None
        rec = latest_report.get("recommended") if latest_report else None
        summary = latest_report.get("summary", {}) if latest_report else {}
        items.append(
            {
                "project_id": p.project_id,
                "name": p.name,
                "location": p.location,
                "status": p.status,
                "adjudicated_proposal_id": p.adjudicated_proposal_id,
                "created_by": p.created_by,
                "created_at": p.created_at,
                "proposals_count": len(p.uploaded_proposals),
                "evaluation_ids": p.evaluation_ids,
                "latest_evaluation_id": latest_eval_id,
                "valid_count": summary.get("valid_count"),
                "discarded_count": summary.get("discarded_count"),
                "recommended_provider": rec.get("provider_name") if rec else None,
                "recommended_tco_usd": rec.get("tco_usd") if rec else None,
                "recommended_tco_ves": rec.get("tco_ves") if rec else None,
                "bcv_rate_usd_ves": (
                    latest_report.get("bcv_rate_usd_ves")
                    if latest_report
                    else (
                        float(p.bcv_rate_usd_ves)
                        if p.bcv_rate_usd_ves is not None
                        else None
                    )
                ),
            }
        )
    return {"projects": items}


@api_router.get("/projects/{project_id}")
async def get_project(request: Request, project_id: str) -> dict[str, Any]:
    resolve_request_user(request, require_auth=True)
    mgr = _manager(request)
    project = mgr.projects.get(project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado.")
    return {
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
        "created_by": project.created_by,
        "created_at": project.created_at,
        "uploaded_proposals": [
            {"filename": u.filename, "size_bytes": u.size_bytes, "sha256": u.sha256}
            for u in project.uploaded_proposals
        ],
        "evaluation_ids": project.evaluation_ids,
    }


@api_router.patch("/projects/{project_id}/status")
async def update_project_status(
    request: Request,
    project_id: str,
    body: ProjectStatusUpdateRequest,
) -> dict[str, Any]:
    if body.status in {"Adjudicado", "Cerrado"}:
        allowed_roles = ("aprobador",)
    else:
        allowed_roles = ("evaluador", "aprobador")

    user = resolve_request_user(
        request, required_roles=allowed_roles, require_auth=True
    )
    mgr = _manager(request)
    try:
        updated = mgr.transition_project_status(
            project_id=project_id,
            new_status=body.status,
            actor_username=user.username,
            actor_role=user.role,
            adjudicated_proposal_id=body.adjudicated_proposal_id,
            reason=body.reason,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return {
        "project_id": updated.project_id,
        "status": updated.status,
        "adjudicated_proposal_id": updated.adjudicated_proposal_id,
    }


@api_router.post("/projects/{project_id}/proposals")
async def upload_proposals(
    request: Request,
    project_id: str,
    files: list[UploadFile] = File(...),
) -> dict[str, Any]:
    user = resolve_request_user(
        request, required_roles=("cargador", "evaluador", "aprobador"), require_auth=True
    )
    mgr = _manager(request)
    if project_id not in mgr.projects:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado.")

    loaded: list[tuple[str, bytes]] = []
    for f in files:
        raw_data = await f.read()
        fname = f.filename or "propuesta.bin"
        safe_name = _validate_upload_or_400(
            mgr,
            user,
            raw_data,
            fname,
            f.content_type,
            "proposal",
            project_id=project_id,
        )
        loaded.append((safe_name, raw_data))

    try:
        refs = mgr.add_proposal_files(
            project_id,
            loaded,
            actor_username=user.username,
            actor_role=user.role,
        )
    except IngestionError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return {
        "project_id": project_id,
        "uploaded": [
            {"filename": r.filename, "size_bytes": r.size_bytes, "sha256": r.sha256}
            for r in refs
        ],
    }


# --- Evaluaciones, SSE y Revisión Humana ---
@api_router.post("/evaluations/run", status_code=status.HTTP_202_ACCEPTED)
async def run_evaluation(
    request: Request,
    project_id: str | None = Form(None),
    project_name: str = Form("Dotación de Laboratorio"),
    location: str = Form("Caracas"),
    reference_budget_usd: str | None = Form(None),
    bcv_rate_usd_ves: str | None = Form(None),
    enable_live_web: bool = Form(True),
    use_llm_crosscheck: bool = Form(False),
    project_file: UploadFile | None = File(None),
    proposals: list[UploadFile] = File(default=[]),
) -> dict[str, Any]:
    user = resolve_request_user(
        request, required_roles=("evaluador", "aprobador"), require_auth=True
    )
    mgr = _manager(request)
    bcv_dec = _parse_optional_decimal(bcv_rate_usd_ves)

    try:
        if project_id:
            if project_id not in mgr.projects:
                raise HTTPException(status_code=404, detail="Proyecto no encontrado.")
            target_project_id = project_id
        else:
            pdf_bytes = await project_file.read() if project_file is not None else None
            pdf_name = (
                project_file.filename if project_file is not None else "proyecto.pdf"
            )
            if pdf_bytes is not None:
                pdf_name = _validate_upload_or_400(
                    mgr,
                    user,
                    pdf_bytes,
                    pdf_name or "proyecto.pdf",
                    project_file.content_type if project_file else None,
                    "project",
                    require_pdf=True,
                )

            project = await mgr.create_project(
                name=project_name,
                location=location,
                reference_budget_usd=_parse_optional_decimal(reference_budget_usd),
                bcv_rate_usd_ves=bcv_dec,
                project_pdf_bytes=pdf_bytes,
                project_filename=pdf_name or "proyecto.pdf",
                actor_username=user.username,
                actor_role=user.role,
            )
            target_project_id = project.project_id

        if proposals:
            loaded: list[tuple[str, bytes]] = []
            for f in proposals:
                raw_data = await f.read()
                fname = f.filename or "propuesta.bin"
                safe_name = _validate_upload_or_400(
                    mgr,
                    user,
                    raw_data,
                    fname,
                    f.content_type,
                    "proposal",
                    project_id=target_project_id,
                )
                loaded.append((safe_name, raw_data))
            mgr.add_proposal_files(
                target_project_id,
                loaded,
                actor_username=user.username,
                actor_role=user.role,
            )

        job = await mgr.start_evaluation(
            project_id=target_project_id,
            enable_live_web=enable_live_web,
            use_llm_crosscheck=use_llm_crosscheck,
            bcv_rate_usd_ves=bcv_dec,
            actor_username=user.username,
            actor_role=user.role,
        )
    except IngestionError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return {
        "evaluation_id": job.evaluation_id,
        "project_id": target_project_id,
        "status": job.status,
        "stream_url": f"/api/v1/evaluations/{job.evaluation_id}/stream",
        "report_url": f"/api/v1/reports/{job.evaluation_id}",
    }


@api_router.get("/evaluations/{evaluation_id}/stream")
async def stream_evaluation_events(
    request: Request, evaluation_id: str
) -> StreamingResponse:
    resolve_request_user(request, require_auth=True)
    mgr = _manager(request)
    if evaluation_id not in mgr.jobs:
        raise HTTPException(status_code=404, detail="Evaluación no encontrada.")

    async def event_generator():
        async for ev in mgr.stream_events(evaluation_id):
            event_name = ev.get("type", "trace")
            if event_name == "ping":
                yield ": keepalive\n\n"
                continue
            data_str = json.dumps(ev, ensure_ascii=False)
            yield f"event: {event_name}\ndata: {data_str}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@api_router.post(
    "/evaluations/{evaluation_id}/reviews",
    status_code=status.HTTP_201_CREATED,
)
async def create_human_review(
    request: Request,
    evaluation_id: str,
    body: HumanReviewRequest,
) -> dict[str, Any]:
    user = resolve_request_user(
        request, required_roles=("evaluador", "aprobador"), require_auth=True
    )
    mgr = _manager(request)
    try:
        review = mgr.add_human_review(
            evaluation_id=evaluation_id,
            proposal_id=body.proposal_id,
            decision=body.decision,
            notes=body.notes,
            actor_username=user.username,
            actor_role=user.role,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return review


@api_router.get("/evaluations/{evaluation_id}/reviews")
async def get_human_reviews(request: Request, evaluation_id: str) -> dict[str, Any]:
    resolve_request_user(request, require_auth=True)
    mgr = _manager(request)
    try:
        reviews = mgr.list_human_reviews(evaluation_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"reviews": reviews}


@api_router.post("/evaluations/{evaluation_id}/chat")
async def chat_with_documents(
    request: Request,
    evaluation_id: str,
    body: RagChatRequest,
) -> dict[str, Any]:
    resolve_request_user(request, require_auth=True)
    mgr = _manager(request)
    if evaluation_id not in mgr.jobs:
        raise HTTPException(status_code=404, detail="Evaluación no encontrada.")
    report = mgr.get_report(evaluation_id)
    if report is None:
        raise HTTPException(status_code=409, detail="La evaluación aún no finaliza.")
    return await request.app.state.rag_chat.answer_question(body.question, report)


# --- Directorio y Antecedentes de Proveedores ---
@api_router.get("/providers")
async def list_providers(request: Request) -> dict[str, Any]:
    resolve_request_user(request, require_auth=True)
    mgr = _manager(request)
    return {"providers": mgr.db.list_providers()}


@api_router.post("/providers", status_code=status.HTTP_201_CREATED)
async def create_provider(
    request: Request,
    body: ProviderCreateRequest,
) -> dict[str, Any]:
    user = resolve_request_user(
        request, required_roles=("cargador", "evaluador", "aprobador"), require_auth=True
    )
    if not body.name.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El nombre o razón social del proveedor es obligatorio.",
        )
    mgr = _manager(request)
    created = mgr.db.create_provider(
        name=body.name,
        rif=body.rif,
        city=body.city,
        contact=body.contact,
    )
    mgr.db.append_audit_log(
        username=user.username,
        role=user.role,
        action="provider.create",
        resource_type="provider",
        resource_id=created["provider_id"],
        details={"name": created["name"], "rif": created["rif"]},
    )
    return created


@api_router.get("/providers/{provider_id}")
async def get_provider_detail(request: Request, provider_id: str) -> dict[str, Any]:
    resolve_request_user(request, require_auth=True)
    mgr = _manager(request)
    detail = mgr.db.get_provider_detail(provider_id)
    if detail is None:
        raise HTTPException(status_code=404, detail="Proveedor no encontrado.")
    return detail


@api_router.patch("/providers/{provider_id}")
async def update_provider(
    request: Request,
    provider_id: str,
    body: ProviderUpdateRequest,
) -> dict[str, Any]:
    user = resolve_request_user(
        request, required_roles=("cargador", "evaluador", "aprobador"), require_auth=True
    )
    mgr = _manager(request)
    updated = mgr.db.update_provider(
        provider_id=provider_id,
        name=body.name,
        rif=body.rif,
        city=body.city,
        contact=body.contact,
    )
    if updated is None:
        raise HTTPException(status_code=404, detail="Proveedor no encontrado.")
    mgr.db.append_audit_log(
        username=user.username,
        role=user.role,
        action="provider.update",
        resource_type="provider",
        resource_id=provider_id,
        details={"name": updated["name"], "rif": updated["rif"]},
    )
    return updated


# --- Reportes y Exportación ---
@api_router.get("/reports/{evaluation_id}")
async def get_report(request: Request, evaluation_id: str) -> Response:
    resolve_request_user(request, require_auth=True)
    mgr = _manager(request)
    job = mgr.jobs.get(evaluation_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Evaluación no encontrada.")
    if job.status == "failed":
        raise HTTPException(
            status_code=500, detail=job.error_message or "Evaluación fallida."
        )
    report = mgr.get_report(evaluation_id)
    if report is None:
        return JSONResponse(
            status_code=status.HTTP_202_ACCEPTED,
            content={"evaluation_id": evaluation_id, "status": job.status},
        )
    return JSONResponse(content=report)


@api_router.get("/reports/{evaluation_id}/markdown")
async def download_report_markdown(request: Request, evaluation_id: str) -> Response:
    resolve_request_user(request, require_auth=True)
    mgr = _manager(request)
    if evaluation_id not in mgr.jobs:
        raise HTTPException(status_code=404, detail="Evaluación no encontrada.")
    report = mgr.get_report(evaluation_id)
    if report is None:
        raise HTTPException(status_code=409, detail="El informe aún no está listo.")
    md = report.get("markdown_report") or export_report_markdown(report)
    return Response(
        content=md.encode("utf-8"),
        media_type="text/markdown; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="informe_{evaluation_id}.md"'
        },
    )


def _build_issued_summary(report: dict[str, Any]) -> dict[str, Any]:
    proj = report.get("project") or {}
    rec = report.get("recommended") or {}
    return {
        "project_name": proj.get("name", ""),
        "location": proj.get("location", ""),
        "status": proj.get("status", ""),
        "recommended_provider": rec.get("provider_name") if rec else "",
        "recommended_tco_usd": rec.get("tco_usd") if rec else None,
        "recommended_tco_ves": rec.get("tco_ves") if rec else None,
    }


@api_router.get("/reports/{evaluation_id}/pdf")
async def download_report_pdf(request: Request, evaluation_id: str) -> Response:
    user = resolve_request_user(request, require_auth=True)
    mgr = _manager(request)
    if evaluation_id not in mgr.jobs:
        raise HTTPException(status_code=404, detail="Evaluación no encontrada.")
    report = mgr.get_report(evaluation_id)
    if report is None:
        raise HTTPException(status_code=409, detail="El informe aún no está listo.")
    seal_data = build_document_seal(
        mgr.vault,
        report,
        doc_type="informe_pdf",
        verify_base_url=str(request.base_url),
    )
    pdf_bytes = export_report_pdf(report, seal_data=seal_data)
    pdf_sha256 = hashlib.sha256(pdf_bytes).hexdigest()
    mgr.db.record_issued_document(
        seal_data=seal_data,
        pdf_sha256=pdf_sha256,
        issued_by=user.username,
        summary=_build_issued_summary(report),
    )
    mgr.db.append_audit_log(
        username=user.username,
        role=user.role,
        action="report.pdf_issued",
        resource_type="issued_document",
        resource_id=seal_data["seal_id"],
        details={"evaluation_id": evaluation_id, "pdf_sha256": pdf_sha256},
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="informe_{evaluation_id}.pdf"',
            "X-SIAE-Seal-Id": seal_data["seal_id"],
            "X-SIAE-Pdf-Sha256": pdf_sha256,
        },
    )


@api_router.get("/reports/{evaluation_id}/verdict-audio")
async def get_verdict_audio(request: Request, evaluation_id: str) -> Response:
    """Genera audio MP3 natural en español del dictamen de comité (permite todos los roles autenticados)."""
    resolve_request_user(request, require_auth=True)
    mgr = _manager(request)
    if evaluation_id not in mgr.jobs:
        raise HTTPException(status_code=404, detail="Evaluación no encontrada.")
    report = mgr.get_report(evaluation_id)
    if report is None:
        raise HTTPException(status_code=409, detail="El informe aún no está listo.")
    script = build_verdict_script(report)
    if not script:
        raise HTTPException(
            status_code=400, detail="El expediente no posee proveedor recomendado."
        )
    try:
        mp3_bytes = await synthesize_spanish_mp3(script)
    except VerdictTTSError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return Response(
        content=mp3_bytes,
        media_type="audio/mpeg",
        headers={"Cache-Control": "private, max-age=3600"},
    )


@api_router.get("/reports/{evaluation_id}/oficio-pdf")
async def download_adjudication_oficio_pdf(
    request: Request, evaluation_id: str
) -> Response:
    user = resolve_request_user(request, require_auth=True)
    mgr = _manager(request)
    if evaluation_id not in mgr.jobs:
        raise HTTPException(status_code=404, detail="Evaluación no encontrada.")
    report = mgr.get_report(evaluation_id)
    if report is None:
        raise HTTPException(status_code=409, detail="El informe aún no está listo.")
    seal_data = build_document_seal(
        mgr.vault,
        report,
        doc_type="oficio_pdf",
        verify_base_url=str(request.base_url),
    )
    pdf_bytes = export_adjudication_oficio_pdf(
        report,
        seal_data=seal_data,
        actor_name=user.full_name or user.username,
    )
    pdf_sha256 = hashlib.sha256(pdf_bytes).hexdigest()
    mgr.db.record_issued_document(
        seal_data=seal_data,
        pdf_sha256=pdf_sha256,
        issued_by=user.username,
        summary=_build_issued_summary(report),
    )
    mgr.db.append_audit_log(
        username=user.username,
        role=user.role,
        action="report.oficio_issued",
        resource_type="issued_document",
        resource_id=seal_data["seal_id"],
        details={"evaluation_id": evaluation_id, "pdf_sha256": pdf_sha256},
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="oficio_adjudicacion_{evaluation_id}.pdf"',
            "X-SIAE-Seal-Id": seal_data["seal_id"],
            "X-SIAE-Pdf-Sha256": pdf_sha256,
        },
    )


@api_router.post("/verify/document")
async def verify_document_pdf(
    request: Request, file: UploadFile = File(...)
) -> dict[str, Any]:
    """Verifica la autenticidad SHA-256 + Ed25519 de un Acta u Oficio PDF descargado."""
    mgr = _manager(request)
    raw_bytes = await file.read()
    max_bytes = get_settings().max_upload_size_mb * 1024 * 1024
    if not raw_bytes or len(raw_bytes) > max_bytes:
        raise HTTPException(status_code=400, detail="Archivo PDF vacío o fuera de límite.")
    if not raw_bytes[:16].lstrip(b"\xef\xbb\xbf \t\r\n").startswith(b"%PDF-"):
        raise HTTPException(status_code=400, detail="El archivo enviado no es un PDF válido.")
    return verify_uploaded_pdf_against_registry(mgr.vault, mgr.db, raw_bytes)


@api_router.get("/verify/seal/{seal_id}")
async def verify_document_by_seal(request: Request, seal_id: str) -> dict[str, Any]:
    """Consulta el estado criptográfico de un sello emitido (escaneo directo del QR)."""
    mgr = _manager(request)
    rec = mgr.db.get_issued_document_by_seal(seal_id.strip().upper())
    if rec is None:
        return {
            "authentic": False,
            "status": "unknown",
            "message": f"No existe registro oficial emitido con el sello '{seal_id}'.",
            "seal_id": seal_id,
            "ed25519_valid": False,
            "summary": {},
        }
    ed_ok = verify_ed25519_signature(
        mgr.vault,
        seal_id=rec["seal_id"],
        evaluation_id=rec["evaluation_id"],
        doc_type=rec["doc_type"],
        dossier_sha256=rec["dossier_sha256"],
        issued_at=rec["issued_at"],
        signature_b64=rec["signature_b64"],
    )
    return {
        "authentic": ed_ok,
        "status": "authentic" if ed_ok else "tampered",
        "message": (
            "SELLO OFICIAL VERIFICADO: Firma Ed25519 válida. Sube el PDF original para comprobar su SHA-256 byte a byte."
            if ed_ok
            else "ALERTA: Firma Ed25519 inválida para este sello."
        ),
        "seal_id": rec["seal_id"],
        "doc_type": rec["doc_type"],
        "evaluation_id": rec["evaluation_id"],
        "expected_sha256": rec["pdf_sha256"],
        "dossier_sha256": rec["dossier_sha256"],
        "public_key_fingerprint": rec.get("public_key_fingerprint", ""),
        "ed25519_valid": ed_ok,
        "issued_at": rec["issued_at"],
        "issued_by": rec["issued_by"],
        "summary": rec.get("summary") or {},
    }


@api_router.get("/evaluations/{evaluation_id}/proposals/{proposal_id}/preview")
async def get_proposal_preview_image(
    request: Request,
    evaluation_id: str,
    proposal_id: str,
    page: int = Query(1, ge=1, le=50),
) -> Response:
    """Renderiza en memoria una vista PNG segura del documento original para Rayos X Forense."""
    resolve_request_user(request, require_auth=True)
    mgr = _manager(request)
    raw_entry = mgr.get_proposal_raw_file(evaluation_id, proposal_id)
    if raw_entry is None:
        raise HTTPException(status_code=404, detail="Archivo original de propuesta no encontrado.")
    filename, raw_bytes = raw_entry
    try:
        png_bytes, media_type = render_proposal_preview(raw_bytes, filename, page=page)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return Response(
        content=png_bytes,
        media_type=media_type,
        headers={"Cache-Control": "no-store"},
    )


@api_router.get("/evaluations/{evaluation_id}/proposals/{proposal_id}/xray")
async def get_proposal_xray_overlays(
    request: Request,
    evaluation_id: str,
    proposal_id: str,
    page: int = Query(1, ge=1, le=50),
) -> dict[str, Any]:
    """Retorna capas forenses (Prompt Injection oculto, choques HW/energía, aritmética)."""
    resolve_request_user(request, require_auth=True)
    mgr = _manager(request)
    report = mgr.get_report(evaluation_id)
    if report is None:
        raise HTTPException(status_code=404, detail="Reporte de evaluación no disponible.")
    row = next(
        (r for r in report.get("comparative_table", []) if r.get("proposal_id") == proposal_id),
        None,
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Propuesta no encontrada en este expediente.")
    raw_entry = mgr.get_proposal_raw_file(evaluation_id, proposal_id)
    filename, raw_bytes = raw_entry if raw_entry else (row.get("filename") or "", None)
    return extract_xray_analysis(raw_bytes, filename, row, page=page)


@api_router.get("/reports/{evaluation_id}/xlsx")
async def download_report_xlsx(request: Request, evaluation_id: str) -> Response:
    resolve_request_user(request, require_auth=True)
    mgr = _manager(request)
    if evaluation_id not in mgr.jobs:
        raise HTTPException(status_code=404, detail="Evaluación no encontrada.")
    report = mgr.get_report(evaluation_id)
    if report is None:
        raise HTTPException(status_code=409, detail="El informe aún no está listo.")
    xlsx_bytes = export_report_xlsx(report)
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": f'attachment; filename="comparativa_{evaluation_id}.xlsx"'
        },
    )


@api_router.get("/reports/{evaluation_id}/csv")
async def download_report_csv(request: Request, evaluation_id: str) -> Response:
    resolve_request_user(request, require_auth=True)
    mgr = _manager(request)
    if evaluation_id not in mgr.jobs:
        raise HTTPException(status_code=404, detail="Evaluación no encontrada.")
    report = mgr.get_report(evaluation_id)
    if report is None:
        raise HTTPException(status_code=409, detail="El informe aún no está listo.")
    csv_bytes = export_report_csv(report)
    return Response(
        content=csv_bytes,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="comparativa_{evaluation_id}.csv"'
        },
    )


@api_router.get("/finance/bcv-rate")
async def get_bcv_rate() -> dict[str, Any]:
    """Retorna la tasa oficial BCV vigente con fallback seguro."""
    return await fetch_live_bcv_rate()


@api_router.get("/reports/{evaluation_id}/salida.json")
async def download_report_salida_json(request: Request, evaluation_id: str) -> Response:
    resolve_request_user(request, require_auth=True)
    from pathlib import Path
    from app.services.batch_runner import build_salida_json_from_report

    mgr = _manager(request)
    job = mgr.jobs.get(evaluation_id)
    try:
        report = mgr.get_report(evaluation_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Evaluación no encontrada.")
    if report is None:
        if job is not None:
            raise HTTPException(status_code=409, detail="El informe aún no está listo.")
        raise HTTPException(status_code=404, detail="Evaluación no encontrada.")

    repo_dir = Path(__file__).resolve().parents[3]
    salida, errors = build_salida_json_from_report(
        report, job=job, repo_dir=repo_dir
    )
    if errors:
        raise HTTPException(
            status_code=500,
            detail="salida.json no superó validación: " + "; ".join(errors),
        )
    return Response(
        content=(json.dumps(salida, indent=2, ensure_ascii=False) + "\n").encode("utf-8"),
        media_type="application/json; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="salida.json"'
        },
    )


# --- Bitácora Inmutable de Auditoría ---
@api_router.get("/audit-logs")
async def get_audit_logs(request: Request) -> dict[str, Any]:
    resolve_request_user(
        request,
        required_roles=("auditor", "aprobador", "evaluador"),
        require_auth=True,
    )
    mgr = _manager(request)
    chain_valid, entries = mgr.db.verify_audit_chain()
    return {
        "chain_valid": chain_valid,
        "total": len(entries),
        "entries": entries,
    }


@api_router.get("/demo/practice-batch")
async def get_practice_batch_manifest(request: Request) -> dict[str, Any]:
    """Retorna el manifiesto del lote oficial de práctica si está disponible en disco."""
    resolve_request_user(request, require_auth=True)
    import mimetypes
    from pathlib import Path
    from app.services.ingestor import ALLOWED_EXTENSIONS

    root_dir = Path(__file__).resolve().parents[3]
    tdr_candidates = (root_dir / "proyecto.pdf", root_dir / "doc_hack" / "proyecto.pdf")
    tdr_path = next((p for p in tdr_candidates if p.is_file()), tdr_candidates[0])
    propuestas_dir = root_dir / "propuestas"

    proposals_list: list[dict[str, Any]] = []
    if propuestas_dir.is_dir():
        for entry in sorted(propuestas_dir.iterdir(), key=lambda p: p.name):
            if entry.is_file() and entry.suffix.lower() in ALLOWED_EXTENSIONS:
                mime, _ = mimetypes.guess_type(entry.name)
                proposals_list.append(
                    {
                        "filename": entry.name,
                        "size_bytes": entry.stat().st_size,
                        "mime_type": mime or "application/octet-stream",
                    }
                )

    return {
        "available": tdr_path.is_file() or len(proposals_list) > 0,
        "project_name": "Dotación de Laboratorio de Computación",
        "location": "La Hoyada, Caracas",
        "reference_budget_usd": "22000",
        "tdr": (
            {
                "filename": "proyecto.pdf",
                "size_bytes": tdr_path.stat().st_size,
                "mime_type": "application/pdf",
            }
            if tdr_path.is_file()
            else None
        ),
        "proposals": proposals_list,
    }


@api_router.get("/demo/practice-file/{kind}/{filename}")
async def download_practice_file(
    request: Request, kind: Literal["tdr", "proposal"], filename: str
) -> Response:
    """Entrega un archivo del lote de práctica al usuario autenticado para precarga en el Wizard."""
    resolve_request_user(request, require_auth=True)
    import mimetypes
    from pathlib import Path
    from app.security.vault import sanitize_filename
    from app.services.ingestor import ALLOWED_EXTENSIONS

    safe_name = sanitize_filename(filename)
    root_dir = Path(__file__).resolve().parents[3]

    if kind == "tdr":
        if safe_name != "proyecto.pdf":
            raise HTTPException(status_code=404, detail="TdR de práctica no encontrado.")
        tdr_candidates = (root_dir / "proyecto.pdf", root_dir / "doc_hack" / "proyecto.pdf")
        target = next((p for p in tdr_candidates if p.is_file()), tdr_candidates[0])
    else:
        ext = Path(safe_name).suffix.lower()
        if ext not in ALLOWED_EXTENSIONS:
            raise HTTPException(status_code=400, detail="Extensión no permitida.")
        propuestas_dir = (root_dir / "propuestas").resolve()
        target = (propuestas_dir / safe_name).resolve()
        if target.parent != propuestas_dir:
            raise HTTPException(status_code=400, detail="Ruta inválida.")

    if not target.is_file():
        raise HTTPException(status_code=404, detail="Archivo de práctica no disponible.")

    mime, _ = mimetypes.guess_type(safe_name)
    return Response(
        content=target.read_bytes(),
        media_type=mime or "application/octet-stream",
    )


# --- Configuración Segura de OpenRouter, Modelos y Fuentes de Mercado ---
class OpenRouterSettingsUpdateRequest(StrictModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    api_key: str | None = None
    clear_custom_api_key: bool = False
    vision_model: str | None = None
    reasoning_model: str | None = None
    embedding_model: str | None = None
    base_url: str | None = None
    reset_to_env: bool = False
    market_region_mode: Literal["global_default", "venezuela_mix"] | None = None
    include_ve_portals: bool | None = None
    selected_ve_portals: list[str] | None = None
    custom_market_domains: list[str] | None = None
    import_markup_pct: float | None = None
    reset_market_defaults: bool = False


class OpenRouterTestRequest(StrictModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    api_key: str | None = None
    reasoning_model: str | None = None
    base_url: str | None = None


@api_router.get("/settings/openrouter")
async def get_openrouter_settings(request: Request) -> dict[str, Any]:
    """Devuelve modelos efectivos, defaults de .env, fuentes de mercado y estado enmascarado de API key."""
    resolve_request_user(request, require_auth=True)
    mgr = _manager(request)
    return build_public_openrouter_config(mgr.db, get_settings())


@api_router.put("/settings/openrouter")
async def update_openrouter_settings(
    request: Request, body: OpenRouterSettingsUpdateRequest
) -> dict[str, Any]:
    """Guarda overrides cifrados AES-256-GCM y aplica en vivo sobre evaluación, mercado y RAG."""
    user = resolve_request_user(
        request, required_roles=("evaluador", "aprobador"), require_auth=True
    )
    mgr = _manager(request)
    cfg = get_settings()

    if body.base_url and not body.base_url.startswith("https://"):
        raise HTTPException(
            status_code=400,
            detail="El endpoint de OpenRouter debe usar HTTPS.",
        )

    validated_custom_domains: list[str] | None = None
    if body.custom_market_domains is not None:
        try:
            validated_custom_domains = normalize_and_validate_market_domains(
                body.custom_market_domains
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    validated_ve_portals: list[str] | None = None
    if body.selected_ve_portals is not None:
        allowed_ve = set(VE_MARKET_PORTAL_PRESETS)
        cleaned_ve: list[str] = []
        for item in body.selected_ve_portals:
            dom = str(item or "").strip().lower()
            if dom not in allowed_ve:
                raise HTTPException(
                    status_code=400,
                    detail=f"Portal VE no reconocido en presets: '{item}'.",
                )
            if dom not in cleaned_ve:
                cleaned_ve.append(dom)
        validated_ve_portals = cleaned_ve

    if body.import_markup_pct is not None:
        if body.import_markup_pct < 0.0 or body.import_markup_pct > 100.0:
            raise HTTPException(
                status_code=400,
                detail="El margen de nacionalización referencial debe estar entre 0% y 100%.",
            )

    if body.reset_to_env:
        mgr.db.delete_setting(OPENROUTER_SETTING_KEY)
        audit_details: dict[str, Any] = {"reset_to_env": True}
    else:
        existing = mgr.db.get_encrypted_setting(OPENROUTER_SETTING_KEY) or {}
        existing_market = resolve_market_sources_config(existing)
        next_payload: dict[str, Any] = {
            "api_key": "" if body.clear_custom_api_key else str(existing.get("api_key") or ""),
            "vision_model": str(existing.get("vision_model") or ""),
            "reasoning_model": str(existing.get("reasoning_model") or ""),
            "embedding_model": str(existing.get("embedding_model") or ""),
            "base_url": str(existing.get("base_url") or ""),
            "market_region_mode": (
                DEFAULT_MARKET_REGION_MODE
                if body.reset_market_defaults
                else existing_market["market_region_mode"]
            ),
            "include_ve_portals": (
                False
                if body.reset_market_defaults
                else existing_market["include_ve_portals"]
            ),
            "selected_ve_portals": (
                []
                if body.reset_market_defaults
                else existing_market["selected_ve_portals"]
            ),
            "custom_market_domains": (
                []
                if body.reset_market_defaults
                else existing_market["custom_market_domains"]
            ),
            "import_markup_pct": (
                0.0
                if body.reset_market_defaults
                else existing_market["import_markup_pct"]
            ),
        }
        api_key_updated = False
        if body.api_key:
            next_payload["api_key"] = body.api_key
            api_key_updated = True
        if body.vision_model is not None:
            next_payload["vision_model"] = body.vision_model
        if body.reasoning_model is not None:
            next_payload["reasoning_model"] = body.reasoning_model
        if body.embedding_model is not None:
            next_payload["embedding_model"] = body.embedding_model
        if body.base_url is not None:
            next_payload["base_url"] = body.base_url.rstrip("/") if body.base_url else ""

        if not body.reset_market_defaults:
            if body.market_region_mode is not None:
                next_payload["market_region_mode"] = body.market_region_mode
            if body.include_ve_portals is not None:
                next_payload["include_ve_portals"] = body.include_ve_portals
            if validated_ve_portals is not None:
                next_payload["selected_ve_portals"] = validated_ve_portals
                if validated_ve_portals and body.include_ve_portals is None:
                    next_payload["include_ve_portals"] = True
            if validated_custom_domains is not None:
                next_payload["custom_market_domains"] = validated_custom_domains
            if body.import_markup_pct is not None:
                next_payload["import_markup_pct"] = round(body.import_markup_pct, 2)

        mgr.db.save_encrypted_setting(
            OPENROUTER_SETTING_KEY, next_payload, updated_by=user.username
        )
        audit_details = {
            "reset_to_env": False,
            "reset_market_defaults": body.reset_market_defaults,
            "api_key_updated": api_key_updated,
            "clear_custom_api_key": body.clear_custom_api_key,
            "vision_model": next_payload["vision_model"] or cfg.openrouter_vision_model,
            "reasoning_model": next_payload["reasoning_model"] or cfg.openrouter_reasoning_model,
            "embedding_model": next_payload["embedding_model"] or cfg.openrouter_embedding_model,
            "market_region_mode": next_payload["market_region_mode"],
            "include_ve_portals": next_payload["include_ve_portals"],
            "custom_market_domains_count": len(next_payload["custom_market_domains"]),
            "import_markup_pct": next_payload["import_markup_pct"],
        }

    apply_openrouter_config_to_app(request.app, mgr.db, cfg)
    mgr.db.append_audit_log(
        username=user.username,
        role=user.role,
        action="settings.openrouter_updated",
        resource_type="system_settings",
        resource_id=OPENROUTER_SETTING_KEY,
        details=audit_details,
    )
    return build_public_openrouter_config(mgr.db, cfg)


@api_router.post("/settings/openrouter/test")
async def test_openrouter_settings(
    request: Request, body: OpenRouterTestRequest
) -> dict[str, Any]:
    """Prueba conectividad en vivo con OpenRouter usando la clave pegada o la activa."""
    resolve_request_user(
        request, required_roles=("evaluador", "aprobador"), require_auth=True
    )
    mgr = _manager(request)
    cfg = get_settings()
    if body.base_url and not body.base_url.startswith("https://"):
        raise HTTPException(
            status_code=400,
            detail="El endpoint de OpenRouter debe usar HTTPS.",
        )

    eff = dict(resolve_effective_openrouter_config(mgr.db, cfg))
    source = str(eff["api_key_source"])
    if body.api_key:
        eff["api_key"] = body.api_key
        source = "candidate_input"
    if body.reasoning_model:
        eff["reasoning_model"] = body.reasoning_model
    if body.base_url:
        eff["base_url"] = body.base_url.rstrip("/")

    test_client = build_openrouter_client_from_config(eff, cfg)
    if test_client is None:
        return {
            "ok": False,
            "model": eff["reasoning_model"],
            "latency_ms": 0,
            "message": "No hay API key de OpenRouter configurada.",
            "source": source,
        }

    result = await test_client.test_connection(model=eff["reasoning_model"])
    result["source"] = source
    return result


@api_router.get("/system/architecture-live")
async def get_architecture_live(request: Request) -> dict[str, Any]:
    """Retorna telemetría real del sistema, módulos y último lote para la vista 2.5D."""
    resolve_request_user(request, require_auth=True)
    mgr = _manager(request)
    return await build_architecture_live_payload(mgr, get_settings())


@api_router.get("/dashboard/summary")
async def get_dashboard_summary(
    request: Request,
    days: int = Query(default=30, ge=1, le=365),
) -> dict[str, Any]:
    """Retorna KPIs, series temporales y alertas reales calculadas desde SQLite."""
    user = resolve_request_user(request, require_auth=True)
    mgr = _manager(request)
    mgr.db.append_audit_log(
        username=user.username,
        role=user.role,
        action="dashboard.view",
        resource_type="dashboard",
        resource_id="summary",
        details={"days": days},
    )
    return build_dashboard_summary(mgr, days=days)
