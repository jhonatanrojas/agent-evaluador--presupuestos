"""Rutas REST y SSE (v1) para proyectos, evaluaciones y reportes."""

from __future__ import annotations

import json
from decimal import Decimal, InvalidOperation
from typing import Any

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile, status
from fastapi.responses import JSONResponse, Response, StreamingResponse

from app.services.evaluation_store import (
    EvaluationManager,
    render_markdown_report,
    render_pdf_report,
)
from app.services.ingestor import IngestionError

api_router = APIRouter(prefix="/api/v1", tags=["evaluations"])


def _manager(request: Request) -> EvaluationManager:
    return request.app.state.evaluation_manager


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


@api_router.post("/projects", status_code=status.HTTP_201_CREATED)
async def create_project(
    request: Request,
    name: str = Form("Dotación de Laboratorio"),
    location: str = Form("Caracas"),
    reference_budget_usd: str | None = Form(None),
    bcv_rate_usd_ves: str | None = Form(None),
    project_file: UploadFile | None = File(None),
) -> dict[str, Any]:
    mgr = _manager(request)
    pdf_bytes = await project_file.read() if project_file is not None else None
    pdf_name = project_file.filename if project_file is not None else "proyecto.pdf"

    try:
        record = await mgr.create_project(
            name=name,
            location=location,
            reference_budget_usd=_parse_optional_decimal(reference_budget_usd),
            bcv_rate_usd_ves=_parse_optional_decimal(bcv_rate_usd_ves),
            project_pdf_bytes=pdf_bytes,
            project_filename=pdf_name or "proyecto.pdf",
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
    mgr = _manager(request)
    items = [
        {
            "project_id": p.project_id,
            "name": p.name,
            "location": p.location,
            "status": p.status,
            "created_at": p.created_at,
            "proposals_count": len(p.uploaded_proposals),
            "evaluation_ids": p.evaluation_ids,
        }
        for p in reversed(list(mgr.projects.values()))
    ]
    return {"projects": items}


@api_router.get("/projects/{project_id}")
async def get_project(request: Request, project_id: str) -> dict[str, Any]:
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
        "created_at": project.created_at,
        "uploaded_proposals": [
            {"filename": u.filename, "size_bytes": u.size_bytes, "sha256": u.sha256}
            for u in project.uploaded_proposals
        ],
        "evaluation_ids": project.evaluation_ids,
    }


@api_router.post("/projects/{project_id}/proposals")
async def upload_proposals(
    request: Request,
    project_id: str,
    files: list[UploadFile] = File(...),
) -> dict[str, Any]:
    mgr = _manager(request)
    if project_id not in mgr.projects:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado.")

    loaded: list[tuple[str, bytes]] = []
    for f in files:
        loaded.append((f.filename or "propuesta.bin", await f.read()))

    try:
        refs = mgr.add_proposal_files(project_id, loaded)
    except IngestionError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return {
        "project_id": project_id,
        "uploaded": [
            {"filename": r.filename, "size_bytes": r.size_bytes, "sha256": r.sha256}
            for r in refs
        ],
    }


@api_router.post("/evaluations/run", status_code=status.HTTP_202_ACCEPTED)
async def run_evaluation(
    request: Request,
    project_id: str | None = Form(None),
    project_name: str = Form("Dotación de Laboratorio"),
    location: str = Form("Caracas"),
    reference_budget_usd: str | None = Form(None),
    bcv_rate_usd_ves: str | None = Form(None),
    enable_live_web: bool = Form(False),
    use_llm_crosscheck: bool = Form(False),
    project_file: UploadFile | None = File(None),
    proposals: list[UploadFile] = File(default=[]),
) -> dict[str, Any]:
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
            project = await mgr.create_project(
                name=project_name,
                location=location,
                reference_budget_usd=_parse_optional_decimal(reference_budget_usd),
                bcv_rate_usd_ves=bcv_dec,
                project_pdf_bytes=pdf_bytes,
                project_filename=pdf_name or "proyecto.pdf",
            )
            target_project_id = project.project_id

        if proposals:
            loaded = [(f.filename or "propuesta.bin", await f.read()) for f in proposals]
            mgr.add_proposal_files(target_project_id, loaded)

        job = await mgr.start_evaluation(
            project_id=target_project_id,
            enable_live_web=enable_live_web,
            use_llm_crosscheck=use_llm_crosscheck,
            bcv_rate_usd_ves=bcv_dec,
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
    mgr = _manager(request)
    if evaluation_id not in mgr.jobs:
        raise HTTPException(status_code=404, detail="Evaluación no encontrada.")

    async def event_generator():
        async for ev in mgr.stream_events(evaluation_id):
            event_name = ev.get("type", "trace")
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


@api_router.get("/reports/{evaluation_id}")
async def get_report(request: Request, evaluation_id: str) -> Response:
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
    mgr = _manager(request)
    if evaluation_id not in mgr.jobs:
        raise HTTPException(status_code=404, detail="Evaluación no encontrada.")
    report = mgr.get_report(evaluation_id)
    if report is None:
        raise HTTPException(status_code=409, detail="El informe aún no está listo.")
    md = report.get("markdown_report") or render_markdown_report(report)
    return Response(
        content=md.encode("utf-8"),
        media_type="text/markdown; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="informe_{evaluation_id}.md"'
        },
    )


@api_router.get("/reports/{evaluation_id}/pdf")
async def download_report_pdf(request: Request, evaluation_id: str) -> Response:
    mgr = _manager(request)
    if evaluation_id not in mgr.jobs:
        raise HTTPException(status_code=404, detail="Evaluación no encontrada.")
    report = mgr.get_report(evaluation_id)
    if report is None:
        raise HTTPException(status_code=409, detail="El informe aún no está listo.")
    pdf_bytes = render_pdf_report(report)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="informe_{evaluation_id}.pdf"'
        },
    )
