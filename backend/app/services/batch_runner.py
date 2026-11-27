"""Orquestador de modo lote concurrente y validador estricto de salida.json."""

from __future__ import annotations

import asyncio
import json
import re
import subprocess
import time
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

from app.models.audit import (
    ArithmeticCheckResult,
    AuditIssue,
    FinancialBreakdown,
    HardwareCompatibilityResult,
    PowerCapacityResult,
    ProposalEvaluation,
    ScopeCheckResult,
    TechnicalScoreBreakdown,
)
from app.models.proposal import ProjectRequirement
from app.security.vault import VaultService
from app.services.agent_graph import ProposalAgentOrchestrator
from app.services.deterministic_auditor import DeterministicAuditor
from app.services.financial import FinancialNormalizer
from app.services.ingestor import ALLOWED_EXTENSIONS, MultimodalIngestor, discover_proposal_files
from app.services.market_search import MarketPriceResearcher
from app.services.openrouter_client import OpenRouterClient
from app.services.ranker import ProposalRanker

RETO_OFICIAL = "propuesta_servicios"
CARACAS_TZ = ZoneInfo("America/Caracas")
REQUIRED_SALIDA_KEYS = {
    "reto",
    "repositorio",
    "commit",
    "inicio",
    "fin",
    "procesados",
    "ranking",
}
_SHA1_RE = re.compile(r"^[0-9a-f]{40}$")
_EXT_SUFFIX_RE = re.compile(r"\.(?:pdf|jpe?g|png|xlsx)$", re.I)


class BatchValidationError(Exception):
    """Error de validación del esquema o invariantes de salida.json."""


def now_caracas() -> datetime:
    """Retorna la hora actual en America/Caracas (-04:00) sin microsegundos."""
    return datetime.now(CARACAS_TZ).replace(microsecond=0)


def format_iso_caracas(dt: datetime) -> str:
    """Formatea un datetime en ISO 8601 con offset de zona horaria."""
    return dt.astimezone(CARACAS_TZ).replace(microsecond=0).isoformat()


def get_git_commit_sha(repo_dir: Path | None = None) -> str:
    """Obtiene dinámicamente el hash SHA-1 de HEAD ejecutando git rev-parse HEAD."""
    cwd = str(repo_dir) if repo_dir else None
    proc = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise BatchValidationError(
            f"No se pudo obtener commit con git rev-parse HEAD: {proc.stderr.strip()}"
        )
    sha = proc.stdout.strip().lower()
    if not _SHA1_RE.match(sha):
        raise BatchValidationError(f"Hash de commit inválido: {sha!r}")
    return sha


def normalize_repo_url(remote_url: str) -> str:
    """Normaliza una URL remota GitLab (HTTPS o SSH) a ruta grupo/proyecto."""
    raw = (remote_url or "").strip()
    if not raw:
        raise BatchValidationError("URL remota Git vacía.")
    if raw.startswith("git@"):
        _, _, path_part = raw.partition(":")
    elif "://" in raw:
        parsed = urlparse(raw)
        path_part = parsed.path
    else:
        path_part = raw

    normalized = path_part.strip("/")
    if normalized.endswith(".git"):
        normalized = normalized[:-4]
    if not normalized:
        raise BatchValidationError(f"No se pudo normalizar repositorio desde {remote_url!r}")
    return normalized


def get_gitlab_repo_path(repo_dir: Path | None = None) -> str:
    """Obtiene la ruta del repositorio desde el remoto origin de GitLab."""
    cwd = str(repo_dir) if repo_dir else None
    proc = subprocess.run(
        ["git", "remote", "get-url", "origin"],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise BatchValidationError(
            f"No se pudo leer remoto origin: {proc.stderr.strip()}"
        )
    return normalize_repo_url(proc.stdout.strip())


def _parse_iso_tz(value: Any, field_name: str, errors: list[str]) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        errors.append(f"'{field_name}' debe ser una cadena ISO 8601 no vacía.")
        return None
    try:
        dt = datetime.fromisoformat(value)
    except ValueError:
        errors.append(f"'{field_name}' no tiene formato ISO 8601 válido: {value!r}.")
        return None
    if dt.tzinfo is None:
        errors.append(f"'{field_name}' debe incluir zona horaria (ej. -04:00).")
        return None
    return dt


def validate_salida_payload(
    payload: Any,
    expected_files: list[str] | None = None,
) -> list[str]:
    """Replica las reglas del validador oficial y retorna lista de errores."""
    errors: list[str] = []
    if not isinstance(payload, dict):
        return ["El contenido raíz de salida.json debe ser un objeto JSON."]

    keys = set(payload.keys())
    missing = sorted(REQUIRED_SALIDA_KEYS - keys)
    extra = sorted(keys - REQUIRED_SALIDA_KEYS)
    if missing:
        errors.append(f"Faltan campos obligatorios: {', '.join(missing)}.")
    if extra:
        errors.append(f"Campos inesperados no permitidos: {', '.join(extra)}.")

    if payload.get("reto") != RETO_OFICIAL:
        errors.append(
            f"'reto' debe ser exactamente '{RETO_OFICIAL}', recibido: {payload.get('reto')!r}."
        )

    repo = payload.get("repositorio")
    if (
        not isinstance(repo, str)
        or not repo.strip()
        or "://" in repo
        or repo.endswith(".git")
    ):
        errors.append(
            "'repositorio' debe ser la ruta del repositorio sin esquema URL ni '.git'."
        )

    commit = payload.get("commit")
    if not isinstance(commit, str) or not _SHA1_RE.match(commit):
        errors.append("'commit' debe ser un hash SHA-1 hexadecimal de 40 caracteres.")

    inicio_dt = _parse_iso_tz(payload.get("inicio"), "inicio", errors)
    fin_dt = _parse_iso_tz(payload.get("fin"), "fin", errors)
    if inicio_dt is not None and fin_dt is not None and inicio_dt > fin_dt:
        errors.append("'inicio' no puede ser posterior a 'fin'.")

    procesados = payload.get("procesados")
    proc_files: list[str] = []
    if not isinstance(procesados, list) or len(procesados) == 0:
        errors.append("'procesados' debe ser una lista no vacía.")
    else:
        seen_files: set[str] = set()
        for idx, item in enumerate(procesados):
            if not isinstance(item, dict) or set(item.keys()) != {"archivo", "hora"}:
                errors.append(
                    f"procesados[{idx}] debe tener exactamente las claves 'archivo' y 'hora'."
                )
                continue
            fname = item.get("archivo")
            if (
                not isinstance(fname, str)
                or not fname.strip()
                or "/" in fname
                or "\\" in fname
                or Path(fname).suffix.lower() not in ALLOWED_EXTENSIONS
            ):
                errors.append(
                    f"procesados[{idx}].archivo inválido o sin extensión permitida: {fname!r}."
                )
            elif fname in seen_files:
                errors.append(f"Archivo duplicado en procesados: {fname!r}.")
            else:
                seen_files.add(fname)
                proc_files.append(fname)

            h_dt = _parse_iso_tz(item.get("hora"), f"procesados[{idx}].hora", errors)
            if h_dt is not None and inicio_dt is not None and fin_dt is not None:
                if not (inicio_dt <= h_dt <= fin_dt):
                    errors.append(
                        f"procesados[{idx}].hora ({item.get('hora')}) fuera del rango [inicio, fin]."
                    )

    if expected_files is not None:
        exp_set = set(expected_files)
        proc_set = set(proc_files)
        if proc_set != exp_set:
            faltan = sorted(exp_set - proc_set)
            sobran = sorted(proc_set - exp_set)
            if faltan:
                errors.append(f"Faltan archivos en procesados: {', '.join(faltan)}.")
            if sobran:
                errors.append(f"Archivos inesperados en procesados: {', '.join(sobran)}.")

    ranking = payload.get("ranking")
    if not isinstance(ranking, list) or len(ranking) == 0:
        errors.append("'ranking' debe ser una lista no vacía de identificadores.")
    else:
        if not all(isinstance(r, str) and r.strip() for r in ranking):
            errors.append("Todos los elementos de 'ranking' deben ser cadenas no vacías.")
        if len(ranking) != len(set(ranking)):
            errors.append("'ranking' contiene propuestas repetidas (invalida el puntaje a 0).")
        for rid in ranking:
            if isinstance(rid, str) and _EXT_SUFFIX_RE.search(rid):
                errors.append(
                    f"El identificador '{rid}' en 'ranking' no debe incluir extensión."
                )

        if proc_files:
            expected_ids = {Path(f).stem for f in proc_files}
            rank_ids = set(ranking)
            omitted = sorted(expected_ids - rank_ids)
            unknown = sorted(rank_ids - expected_ids)
            if omitted:
                errors.append(f"Propuestas omitidas en ranking: {', '.join(omitted)}.")
            if unknown:
                errors.append(f"IDs en ranking sin archivo correspondiente: {', '.join(unknown)}.")

    return errors


def build_salida_json_from_report(
    report: dict[str, Any],
    *,
    job: Any = None,
    repo_dir: Path | None = None,
) -> tuple[dict[str, Any], list[str]]:
    """Construye y valida el payload oficial salida.json a partir de un informe web."""
    effective_repo_dir = repo_dir or Path(__file__).resolve().parents[3]
    try:
        commit_sha = get_git_commit_sha(effective_repo_dir)
    except Exception:
        commit_sha = "0" * 40
    try:
        repositorio = get_gitlab_repo_path(effective_repo_dir)
    except Exception:
        repositorio = "hackathon-ia/propuesta_servicios"

    inicio = (
        report.get("started_at")
        or (getattr(job, "created_at", None) if job is not None else None)
        or report.get("generated_at")
        or format_iso_caracas(now_caracas())
    )
    fin = (
        report.get("finished_at")
        or (getattr(job, "finished_at", None) if job is not None else None)
        or report.get("generated_at")
        or inicio
    )
    table = report.get("comparative_table", [])
    ts_map = {
        item["archivo"]: item["hora"]
        for item in (report.get("processed_timestamps") or [])
        if isinstance(item, dict) and item.get("archivo") and item.get("hora")
    }

    def _iso_key(val: str) -> datetime:
        try:
            return datetime.fromisoformat(val)
        except ValueError:
            return now_caracas()

    procesados = [
        {
            "archivo": row.get("filename") or f"{row['proposal_id']}.pdf",
            "hora": max(inicio, ts_map.get(row.get("filename"), fin), key=_iso_key),
        }
        for row in table
    ]
    if procesados:
        fin = max([fin, *(p["hora"] for p in procesados)], key=_iso_key)

    salida: dict[str, Any] = {
        "reto": RETO_OFICIAL,
        "repositorio": repositorio,
        "commit": commit_sha,
        "inicio": inicio,
        "fin": fin,
        "procesados": procesados,
        "ranking": [row["proposal_id"] for row in table],
    }
    return salida, validate_salida_payload(salida)


@dataclass(frozen=True)
class BatchRunResult:
    """Resultado completo de una ejecución de modo lote."""

    salida: dict[str, Any]
    evaluations: list[ProposalEvaluation]
    report_vault_path: str
    duration_seconds: float


class BatchRunner:
    """Ejecutor concurrente de lotes de propuestas con generación verificada de salida.json."""

    def __init__(
        self,
        vault: VaultService,
        openrouter_client: OpenRouterClient | None = None,
        enable_live_web: bool = False,
        use_llm_crosscheck: bool = False,
        use_llm_rerank: bool = False,
        max_concurrency: int = 8,
        bcv_rate_usd_ves: Decimal | None = None,
    ) -> None:
        self.vault = vault
        self.openrouter_client = openrouter_client
        self.enable_live_web = enable_live_web
        self.use_llm_crosscheck = use_llm_crosscheck
        self.use_llm_rerank = use_llm_rerank
        self.max_concurrency = max(1, max_concurrency)
        self.bcv_rate_usd_ves = bcv_rate_usd_ves

        self.ingestor = MultimodalIngestor(
            vault=vault, openrouter_client=openrouter_client
        )
        self.auditor = DeterministicAuditor(openrouter_client=openrouter_client)
        self.market_researcher = MarketPriceResearcher(
            vault=vault,
            openrouter_client=openrouter_client,
            enable_live_web=enable_live_web,
            timeout_seconds=4.5,
            max_concurrency=min(self.max_concurrency, 5),
        )
        self.financial_normalizer = FinancialNormalizer()
        self.ranker = ProposalRanker(
            auditor=self.auditor,
            market_researcher=self.market_researcher,
            financial_normalizer=self.financial_normalizer,
        )

    async def run_batch(
        self,
        lote_dir: Path,
        output_path: Path | None = None,
        repo_dir: Path | None = None,
        repositorio_override: str | None = None,
    ) -> BatchRunResult:
        """Procesa el lote completo de forma paralela, rankea y escribe salida.json."""
        lote_path = Path(lote_dir).resolve()
        propuestas_dir = lote_path / "propuestas"
        if not propuestas_dir.is_dir():
            raise FileNotFoundError(
                f"No existe la carpeta 'propuestas/' dentro de {lote_path}"
            )

        proposal_files = discover_proposal_files(propuestas_dir)
        if not proposal_files:
            raise BatchValidationError(
                f"No se encontraron propuestas válidas en {propuestas_dir}"
            )

        inicio_dt = now_caracas()
        t0 = time.perf_counter()

        project_pdf = lote_path / "proyecto.pdf"
        project_req: ProjectRequirement | None = None
        if project_pdf.is_file():
            project_req = await self.ingestor.ingest_project_pdf(project_pdf)

        project_loc = (
            project_req.location
            if project_req and project_req.location
            else "Caracas"
        )
        sem = asyncio.Semaphore(self.max_concurrency)
        orchestrator = ProposalAgentOrchestrator(
            ingestor=self.ingestor,
            auditor=self.auditor,
            market_researcher=self.market_researcher,
            financial_normalizer=self.financial_normalizer,
            ranker=self.ranker,
            openrouter_client=self.openrouter_client,
        )
        bcv_rate = self.financial_normalizer.resolve_bcv_rate(self.bcv_rate_usd_ves)

        async def _process_one(path: Path) -> tuple[str, datetime, ProposalEvaluation]:
            async with sem:
                try:
                    raw_bytes = path.read_bytes()
                    state = await orchestrator.run_proposal(
                        raw_bytes=raw_bytes,
                        filename=path.name,
                        project=project_req,
                        project_location=project_loc,
                        bcv_rate=self.bcv_rate_usd_ves,
                        enable_llm_tool_loop=self.use_llm_crosscheck,
                    )
                    assert state.evaluation is not None
                    ev = state.evaluation
                    if ev.proposal_id != path.stem or ev.filename != path.name:
                        ev = ev.model_copy(
                            update={"proposal_id": path.stem, "filename": path.name}
                        )
                except Exception as exc:
                    ev = ProposalEvaluation(
                        proposal_id=path.stem,
                        filename=path.name,
                        provider_name=path.stem,
                        status="discarded",
                        discard_reasons=[
                            AuditIssue(
                                code="incomplete_scope",
                                severity="discard",
                                title="Error en ingesta o validación de archivo",
                                detail=f"No se pudo procesar '{path.name}': {exc}",
                            )
                        ],
                        arithmetic=ArithmeticCheckResult(passed=False),
                        scope=ScopeCheckResult(
                            passed=False, missing_items=[f"Error de lectura: {exc}"]
                        ),
                        hardware=HardwareCompatibilityResult(passed=False),
                        power=PowerCapacityResult(passed=False),
                        financial=FinancialBreakdown(
                            bcv_rate_usd_ves=bcv_rate,
                            declared_total_usd=Decimal("0.00"),
                            validated_subtotal_usd=Decimal("0.00"),
                            tco_usd=Decimal("0.00"),
                            tco_ves=Decimal("0.00"),
                        ),
                        technical_score=TechnicalScoreBreakdown(),
                        dictamen_summary=f"DESCARTADA: error procesando {path.name}: {exc}",
                    )
                done_dt = max(now_caracas(), inicio_dt)
                return path.name, done_dt, ev

        processed_results = list(
            await asyncio.gather(*(_process_one(p) for p in proposal_files))
        )

        ranked_evaluations = self.ranker.rank_evaluations(
            [ev for _, _, ev in processed_results]
        )
        if (
            (self.use_llm_rerank or self.use_llm_crosscheck)
            and self.openrouter_client is not None
            and self.openrouter_client.is_configured()
        ):
            valid_evs = [ev for ev in ranked_evaluations if ev.status == "valid"]
            discarded_evs = [ev for ev in ranked_evaluations if ev.status != "valid"]
            refined_valid = await self.ranker.refine_valid_order_with_llm(
                valid=valid_evs,
                project=project_req,
                openrouter_client=self.openrouter_client,
            )
            ranked_evaluations = self.ranker.finalize_ranked_order(
                refined_valid, discarded_evs
            )

        max_proc_dt = max(dt for _, dt, _ in processed_results)
        fin_dt = max(now_caracas(), max_proc_dt)

        effective_repo_dir = repo_dir or Path(__file__).resolve().parents[3]
        commit_sha = get_git_commit_sha(effective_repo_dir)
        repositorio = (
            repositorio_override.strip()
            if repositorio_override
            else get_gitlab_repo_path(effective_repo_dir)
        )

        salida: dict[str, Any] = {
            "reto": RETO_OFICIAL,
            "repositorio": repositorio,
            "commit": commit_sha,
            "inicio": format_iso_caracas(inicio_dt),
            "fin": format_iso_caracas(fin_dt),
            "procesados": [
                {"archivo": fname, "hora": format_iso_caracas(dt)}
                for fname, dt, _ in processed_results
            ],
            "ranking": [ev.proposal_id for ev in ranked_evaluations],
        }

        validation_errors = validate_salida_payload(
            salida, expected_files=[p.name for p in proposal_files]
        )
        if validation_errors:
            raise BatchValidationError(
                "salida.json no superó la validación: " + " | ".join(validation_errors)
            )

        report_payload = {
            "salida": salida,
            "evaluations": [ev.model_dump(mode="json") for ev in ranked_evaluations],
        }
        report_blob = self.vault.store_encrypted_file(
            data=json.dumps(report_payload, ensure_ascii=False).encode("utf-8"),
            category="reports",
            original_filename="batch_report.json",
        )

        if output_path is not None:
            out = Path(output_path)
            out.parent.mkdir(parents=True, exist_ok=True)
            tmp_out = out.with_suffix(out.suffix + ".tmp")
            tmp_out.write_text(
                json.dumps(salida, indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
            tmp_out.replace(out)

        return BatchRunResult(
            salida=salida,
            evaluations=ranked_evaluations,
            report_vault_path=report_blob.relative_path,
            duration_seconds=round(time.perf_counter() - t0, 4),
        )
