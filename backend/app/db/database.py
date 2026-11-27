"""Persistencia SQLite con campos sensibles cifrados AES-256-GCM y bitácora SHA-256."""

from __future__ import annotations

import hashlib
import json
import re
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import DateTime, Integer, String, Text, create_engine, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

from app.security.vault import VaultError, VaultService

CARACAS_TZ = ZoneInfo("America/Caracas")
GENESIS_HASH = "0" * 64


def now_caracas_iso() -> str:
    return datetime.now(CARACAS_TZ).replace(microsecond=0).isoformat()


def _clean_field(value: str | None) -> str:
    """Limpia cadenas vacías o literales 'None'/'null'/'undefined' heredados."""
    if value is None:
        return ""
    cleaned = str(value).strip()
    if cleaned.lower() in {"none", "null", "undefined", "nan"}:
        return ""
    return cleaned


def _normalize_provider_key(rif: str, name: str) -> str:
    clean_rif = re.sub(r"[^A-Z0-9]", "", (rif or "").upper())
    if clean_rif:
        return f"RIF:{clean_rif}"
    clean_name = re.sub(r"[^a-z0-9]", "", (name or "").lower())
    return f"NAME:{clean_name or uuid.uuid4().hex[:8]}"


class Base(DeclarativeBase):
    """Base declarativa SQLAlchemy."""


class UserRow(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(160))
    role: Mapped[str] = mapped_column(String(32))
    password_hash: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[str] = mapped_column(String(40))


class ProjectRow(Base):
    __tablename__ = "projects"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(Text)
    location: Mapped[str] = mapped_column(Text)
    reference_budget_usd: Mapped[str | None] = mapped_column(Text, nullable=True)
    bcv_rate_usd_ves: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(String(64), default="En recepción")
    adjudicated_proposal_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    requirement_enc: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[str] = mapped_column(String(64), default="system")
    created_at: Mapped[str] = mapped_column(String(40))
    updated_at: Mapped[str] = mapped_column(String(40))


class ProjectUploadRow(Base):
    __tablename__ = "project_uploads"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    project_id: Mapped[str] = mapped_column(String(64), index=True)
    filename: Mapped[str] = mapped_column(Text)
    vault_blob_path: Mapped[str] = mapped_column(String(512))
    sha256: Mapped[str] = mapped_column(String(64))
    size_bytes: Mapped[int] = mapped_column(Integer)
    uploaded_at: Mapped[str] = mapped_column(String(40))


class EvaluationRow(Base):
    __tablename__ = "evaluations"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    project_id: Mapped[str] = mapped_column(String(64), index=True)
    status: Mapped[str] = mapped_column(String(32))
    report_vault_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    recommended_proposal_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    valid_count: Mapped[int] = mapped_column(Integer, default=0)
    discarded_count: Mapped[int] = mapped_column(Integer, default=0)
    bcv_rate_usd_ves: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[str] = mapped_column(String(40))
    finished_at: Mapped[str | None] = mapped_column(String(40), nullable=True)


class HumanReviewRow(Base):
    __tablename__ = "human_reviews"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    evaluation_id: Mapped[str] = mapped_column(String(64), index=True)
    project_id: Mapped[str] = mapped_column(String(64), index=True)
    proposal_id: Mapped[str] = mapped_column(Text)
    decision: Mapped[str] = mapped_column(Text)
    notes_enc: Mapped[str] = mapped_column(Text)
    reviewer_username: Mapped[str] = mapped_column(String(64))
    reviewer_role: Mapped[str] = mapped_column(String(32))
    created_at: Mapped[str] = mapped_column(String(40))


class ProviderRow(Base):
    __tablename__ = "providers"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    canonical_key: Mapped[str] = mapped_column(String(160), unique=True, index=True)
    name: Mapped[str] = mapped_column(Text)
    rif: Mapped[str] = mapped_column(Text, default="")
    city: Mapped[str] = mapped_column(Text, default="")
    contact_enc: Mapped[str | None] = mapped_column(Text, nullable=True)
    total_participations: Mapped[int] = mapped_column(Integer, default=0)
    valid_participations: Mapped[int] = mapped_column(Integer, default=0)
    discarded_participations: Mapped[int] = mapped_column(Integer, default=0)
    prompt_injection_incidents: Mapped[int] = mapped_column(Integer, default=0)
    arithmetic_incidents: Mapped[int] = mapped_column(Integer, default=0)
    overprice_incidents: Mapped[int] = mapped_column(Integer, default=0)
    other_discard_incidents: Mapped[int] = mapped_column(Integer, default=0)
    last_seen_at: Mapped[str] = mapped_column(String(40))


class ProviderHistoryRow(Base):
    __tablename__ = "provider_history"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    provider_id: Mapped[str] = mapped_column(String(64), index=True)
    project_id: Mapped[str] = mapped_column(String(64), index=True)
    evaluation_id: Mapped[str] = mapped_column(String(64), index=True)
    proposal_id: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text)
    tco_usd: Mapped[str] = mapped_column(Text)
    discard_codes_json: Mapped[str] = mapped_column(Text, default="")
    recorded_at: Mapped[str] = mapped_column(String(40))


class AuditLogRow(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    timestamp: Mapped[str] = mapped_column(String(40))
    username: Mapped[str] = mapped_column(String(64))
    role: Mapped[str] = mapped_column(String(32))
    action: Mapped[str] = mapped_column(String(96))
    resource_type: Mapped[str] = mapped_column(String(64))
    resource_id: Mapped[str] = mapped_column(String(128))
    details_enc: Mapped[str] = mapped_column(Text)
    prev_hash: Mapped[str] = mapped_column(String(64))
    entry_hash: Mapped[str] = mapped_column(String(64))


class IssuedDocumentRow(Base):
    __tablename__ = "issued_documents"

    seal_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    evaluation_id: Mapped[str] = mapped_column(String(64), index=True)
    doc_type: Mapped[str] = mapped_column(String(32))
    pdf_sha256: Mapped[str] = mapped_column(String(64), index=True)
    dossier_sha256: Mapped[str] = mapped_column(String(64))
    signature_b64: Mapped[str] = mapped_column(String(128))
    public_key_fingerprint: Mapped[str] = mapped_column(String(32))
    issued_by: Mapped[str] = mapped_column(String(64))
    issued_at: Mapped[str] = mapped_column(String(40))
    summary_enc: Mapped[str] = mapped_column(Text)


class SystemSettingRow(Base):
    __tablename__ = "system_settings"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    payload_enc: Mapped[str] = mapped_column(Text)
    updated_by: Mapped[str] = mapped_column(String(64), default="system")
    updated_at: Mapped[str] = mapped_column(String(40))


def _compute_audit_hash(
    prev_hash: str,
    timestamp: str,
    username: str,
    role: str,
    action: str,
    resource_type: str,
    resource_id: str,
    details_json: str,
) -> str:
    payload = "|".join(
        [
            prev_hash,
            timestamp,
            username,
            role,
            action,
            resource_type,
            resource_id,
            details_json,
        ]
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def compute_provider_alerts(row: ProviderRow) -> list[dict[str, str]]:
    """Genera alertas automáticas de riesgo y reincidencia para un proveedor."""
    alerts: list[dict[str, str]] = []
    if row.prompt_injection_incidents > 0:
        alerts.append(
            {
                "level": "critical",
                "code": "prompt_injection_history",
                "message": (
                    f"ALERTA CRÍTICA: {row.prompt_injection_incidents} intento(s) previo(s) "
                    "de manipulación a la IA (Prompt Injection)."
                ),
            }
        )
    if row.arithmetic_incidents > 0:
        alerts.append(
            {
                "level": "high",
                "code": "arithmetic_history",
                "message": (
                    f"Antecedente de inconsistencias aritméticas ({row.arithmetic_incidents})."
                ),
            }
        )
    if row.overprice_incidents > 0:
        alerts.append(
            {
                "level": "high",
                "code": "overprice_history",
                "message": (
                    f"Antecedente de sobrecosto/condiciones abusivas ({row.overprice_incidents})."
                ),
            }
        )
    if row.discarded_participations >= 2:
        alerts.append(
            {
                "level": "warning",
                "code": "repeat_discard",
                "message": (
                    f"Proveedor reincidente: descartado en {row.discarded_participations} "
                    f"de {row.total_participations} participaciones."
                ),
            }
        )
    return alerts


class PlatformDatabase:
    """Capa de acceso SQLite con cifrado AES-256-GCM en campos sensibles."""

    def __init__(self, db_path: Path | str, vault: VaultService) -> None:
        self.db_path = Path(db_path).resolve()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.vault = vault
        self.engine = create_engine(
            f"sqlite:///{self.db_path}",
            connect_args={"check_same_thread": False},
            future=True,
        )
        Base.metadata.create_all(self.engine)
        self._session_factory = sessionmaker(
            bind=self.engine, expire_on_commit=False, class_=Session
        )

    def session(self) -> Session:
        return self._session_factory()

    def _enc_str(self, value: str | None, aad: str) -> str:
        return self.vault.encrypt_text(_clean_field(value), aad=aad)

    def _dec_str(self, token: str | None, aad: str) -> str:
        if not token:
            return ""
        try:
            return _clean_field(self.vault.decrypt_text(token, aad=aad))
        except VaultError:
            return ""

    # --- Usuarios ---
    def get_user_by_username(self, username: str) -> UserRow | None:
        with self.session() as s:
            return s.scalar(select(UserRow).where(UserRow.username == username))

    def upsert_user(
        self, username: str, full_name: str, role: str, password_hash: str
    ) -> UserRow:
        with self.session() as s:
            existing = s.scalar(select(UserRow).where(UserRow.username == username))
            if existing is not None:
                return existing
            row = UserRow(
                id=uuid.uuid4().hex[:12],
                username=username,
                full_name=full_name,
                role=role,
                password_hash=password_hash,
                created_at=now_caracas_iso(),
            )
            s.add(row)
            s.commit()
            s.refresh(row)
            return row

    # --- Proyectos y Cargas ---
    def save_project(
        self,
        project_id: str,
        name: str,
        location: str,
        reference_budget_usd: str | None,
        bcv_rate_usd_ves: str | None,
        status: str,
        created_by: str,
        created_at: str,
        requirement_dict: dict[str, Any] | None = None,
    ) -> None:
        req_enc = (
            self.vault.encrypt_json(requirement_dict, aad=f"proj:{project_id}")
            if requirement_dict is not None
            else None
        )
        with self.session() as s:
            row = ProjectRow(
                id=project_id,
                name=self._enc_str(name, aad=f"proj:{project_id}:name"),
                location=self._enc_str(location, aad=f"proj:{project_id}:location"),
                reference_budget_usd=(
                    self._enc_str(reference_budget_usd, aad=f"proj:{project_id}:budget")
                    if reference_budget_usd is not None
                    else None
                ),
                bcv_rate_usd_ves=bcv_rate_usd_ves,
                status=status,
                requirement_enc=req_enc,
                created_by=created_by,
                created_at=created_at,
                updated_at=created_at,
            )
            s.add(row)
            s.commit()

    def update_project_status(
        self,
        project_id: str,
        status: str,
        bcv_rate_usd_ves: str | None = None,
        adjudicated_proposal_id: str | None = None,
    ) -> None:
        with self.session() as s:
            row = s.get(ProjectRow, project_id)
            if row is None:
                return
            row.status = status
            if bcv_rate_usd_ves is not None:
                row.bcv_rate_usd_ves = bcv_rate_usd_ves
            if adjudicated_proposal_id is not None:
                row.adjudicated_proposal_id = self._enc_str(
                    adjudicated_proposal_id, aad=f"proj:{project_id}:adj"
                )
            row.updated_at = now_caracas_iso()
            s.commit()

    def add_upload(
        self,
        project_id: str,
        filename: str,
        vault_blob_path: str,
        sha256: str,
        size_bytes: int,
    ) -> None:
        upload_id = uuid.uuid4().hex[:12]
        with self.session() as s:
            row = ProjectUploadRow(
                id=upload_id,
                project_id=project_id,
                filename=self._enc_str(filename, aad=f"upload:{upload_id}:filename"),
                vault_blob_path=vault_blob_path,
                sha256=sha256,
                size_bytes=size_bytes,
                uploaded_at=now_caracas_iso(),
            )
            s.add(row)
            s.commit()

    def load_all_projects(self) -> list[dict[str, Any]]:
        with self.session() as s:
            projects = s.scalars(select(ProjectRow)).all()
            out: list[dict[str, Any]] = []
            for p in projects:
                uploads = s.scalars(
                    select(ProjectUploadRow).where(ProjectUploadRow.project_id == p.id)
                ).all()
                evals = s.scalars(
                    select(EvaluationRow).where(EvaluationRow.project_id == p.id)
                ).all()
                req = None
                if p.requirement_enc:
                    try:
                        req = self.vault.decrypt_json(
                            p.requirement_enc, aad=f"proj:{p.id}"
                        )
                    except VaultError:
                        req = None
                out.append(
                    {
                        "project_id": p.id,
                        "name": self._dec_str(p.name, aad=f"proj:{p.id}:name") or "Proyecto",
                        "location": self._dec_str(p.location, aad=f"proj:{p.id}:location") or "Caracas",
                        "reference_budget_usd": (
                            self._dec_str(p.reference_budget_usd, aad=f"proj:{p.id}:budget") or None
                            if p.reference_budget_usd
                            else None
                        ),
                        "bcv_rate_usd_ves": p.bcv_rate_usd_ves,
                        "status": p.status,
                        "adjudicated_proposal_id": (
                            self._dec_str(p.adjudicated_proposal_id, aad=f"proj:{p.id}:adj") or None
                            if p.adjudicated_proposal_id
                            else None
                        ),
                        "created_by": p.created_by,
                        "created_at": p.created_at,
                        "requirement": req,
                        "uploads": [
                            {
                                "filename": self._dec_str(u.filename, aad=f"upload:{u.id}:filename") or "archivo.bin",
                                "vault_blob_path": u.vault_blob_path,
                                "sha256": u.sha256,
                                "size_bytes": u.size_bytes,
                            }
                            for u in uploads
                        ],
                        "evaluations": [
                            {
                                "evaluation_id": e.id,
                                "status": e.status,
                                "report_vault_path": e.report_vault_path,
                                "created_at": e.created_at,
                                "finished_at": e.finished_at,
                            }
                            for e in evals
                        ],
                    }
                )
            return out

    # --- Evaluaciones ---
    def save_evaluation(
        self,
        evaluation_id: str,
        project_id: str,
        status: str,
        created_at: str,
    ) -> None:
        with self.session() as s:
            s.add(
                EvaluationRow(
                    id=evaluation_id,
                    project_id=project_id,
                    status=status,
                    created_at=created_at,
                )
            )
            s.commit()

    def finish_evaluation(
        self,
        evaluation_id: str,
        status: str,
        report_vault_path: str | None,
        recommended_proposal_id: str | None,
        valid_count: int,
        discarded_count: int,
        bcv_rate_usd_ves: str | None,
        finished_at: str,
    ) -> None:
        with self.session() as s:
            row = s.get(EvaluationRow, evaluation_id)
            if row is None:
                return
            row.status = status
            row.report_vault_path = report_vault_path
            row.recommended_proposal_id = (
                self._enc_str(recommended_proposal_id, aad=f"eval:{evaluation_id}:rec")
                if recommended_proposal_id
                else None
            )
            row.valid_count = valid_count
            row.discarded_count = discarded_count
            row.bcv_rate_usd_ves = bcv_rate_usd_ves
            row.finished_at = finished_at
            s.commit()

    # --- Revisiones Humanas (cifradas en reposo) ---
    def add_human_review(
        self,
        evaluation_id: str,
        project_id: str,
        proposal_id: str,
        decision: str,
        notes: str,
        reviewer_username: str,
        reviewer_role: str,
    ) -> dict[str, Any]:
        review_id = uuid.uuid4().hex[:12]
        created_at = now_caracas_iso()
        proposal_enc = self._enc_str(proposal_id, aad=f"rev:{review_id}:prop")
        decision_enc = self._enc_str(decision, aad=f"rev:{review_id}:dec")
        notes_enc = self.vault.encrypt_text(notes or "", aad=f"rev:{review_id}")
        with self.session() as s:
            row = HumanReviewRow(
                id=review_id,
                evaluation_id=evaluation_id,
                project_id=project_id,
                proposal_id=proposal_enc,
                decision=decision_enc,
                notes_enc=notes_enc,
                reviewer_username=reviewer_username,
                reviewer_role=reviewer_role,
                created_at=created_at,
            )
            s.add(row)
            s.commit()
        return {
            "review_id": review_id,
            "evaluation_id": evaluation_id,
            "project_id": project_id,
            "proposal_id": proposal_id,
            "decision": decision,
            "notes": notes,
            "reviewer_username": reviewer_username,
            "reviewer_role": reviewer_role,
            "created_at": created_at,
        }

    def list_human_reviews(self, evaluation_id: str) -> list[dict[str, Any]]:
        with self.session() as s:
            rows = s.scalars(
                select(HumanReviewRow)
                .where(HumanReviewRow.evaluation_id == evaluation_id)
                .order_by(HumanReviewRow.created_at.desc())
            ).all()
            out: list[dict[str, Any]] = []
            for r in rows:
                try:
                    notes = self.vault.decrypt_text(r.notes_enc, aad=f"rev:{r.id}")
                except VaultError:
                    notes = "[Error descifrando nota]"
                out.append(
                    {
                        "review_id": r.id,
                        "evaluation_id": r.evaluation_id,
                        "project_id": r.project_id,
                        "proposal_id": self._dec_str(r.proposal_id, aad=f"rev:{r.id}:prop"),
                        "decision": self._dec_str(r.decision, aad=f"rev:{r.id}:dec"),
                        "notes": notes,
                        "reviewer_username": r.reviewer_username,
                        "reviewer_role": r.reviewer_role,
                        "created_at": r.created_at,
                    }
                )
            return out

    # --- Directorio y Antecedentes de Proveedores ---
    def record_provider_participation(
        self,
        name: str,
        rif: str,
        city: str,
        contact: str,
        project_id: str,
        evaluation_id: str,
        proposal_id: str,
        status: str,
        tco_usd: str,
        discard_codes: list[str],
    ) -> dict[str, Any]:
        clean_name = _clean_field(name) or proposal_id
        clean_rif = _clean_field(rif)
        clean_city = _clean_field(city)
        clean_contact = _clean_field(contact)
        canonical = self.vault.blind_index(
            "provider_key", _normalize_provider_key(clean_rif, clean_name)
        )
        now_ts = now_caracas_iso()

        with self.session() as s:
            prov = s.scalar(
                select(ProviderRow).where(ProviderRow.canonical_key == canonical)
            )
            if prov is None:
                prov_id = uuid.uuid4().hex[:12]
                contact_enc = (
                    self.vault.encrypt_text(clean_contact, aad=f"prov:{prov_id}")
                    if clean_contact
                    else None
                )
                prov = ProviderRow(
                    id=prov_id,
                    canonical_key=canonical,
                    name=self._enc_str(clean_name, aad=f"prov:{prov_id}:name"),
                    rif=self._enc_str(clean_rif, aad=f"prov:{prov_id}:rif"),
                    city=self._enc_str(clean_city, aad=f"prov:{prov_id}:city"),
                    contact_enc=contact_enc,
                    last_seen_at=now_ts,
                )
                s.add(prov)
                s.flush()
            else:
                cur_name = self._dec_str(prov.name, aad=f"prov:{prov.id}:name")
                cur_rif = self._dec_str(prov.rif, aad=f"prov:{prov.id}:rif")
                cur_city = self._dec_str(prov.city, aad=f"prov:{prov.id}:city")
                if clean_name and len(clean_name) > len(cur_name):
                    prov.name = self._enc_str(clean_name, aad=f"prov:{prov.id}:name")
                if clean_rif and not cur_rif:
                    prov.rif = self._enc_str(clean_rif, aad=f"prov:{prov.id}:rif")
                if clean_city and not cur_city:
                    prov.city = self._enc_str(clean_city, aad=f"prov:{prov.id}:city")
                if clean_contact and not prov.contact_enc:
                    prov.contact_enc = self.vault.encrypt_text(
                        clean_contact, aad=f"prov:{prov.id}"
                    )
                prov.last_seen_at = now_ts

            # Evitar duplicar historial si ya se registró misma evaluation_id + proposal_id
            eval_histories = s.scalars(
                select(ProviderHistoryRow).where(
                    ProviderHistoryRow.evaluation_id == evaluation_id
                )
            ).all()
            already_recorded = any(
                self._dec_str(h.proposal_id, aad=f"phist:{h.id}:prop") == proposal_id
                for h in eval_histories
            )
            if not already_recorded:
                prov.total_participations += 1
                if status == "valid":
                    prov.valid_participations += 1
                else:
                    prov.discarded_participations += 1
                    codes_set = set(discard_codes)
                    if "prompt_injection" in codes_set:
                        prov.prompt_injection_incidents += 1
                    if "arithmetic_error" in codes_set:
                        prov.arithmetic_incidents += 1
                    if "abusive_cost_or_terms" in codes_set:
                        prov.overprice_incidents += 1
                    if codes_set - {
                        "prompt_injection",
                        "arithmetic_error",
                        "abusive_cost_or_terms",
                    }:
                        prov.other_discard_incidents += 1

                hist_id = uuid.uuid4().hex[:12]
                s.add(
                    ProviderHistoryRow(
                        id=hist_id,
                        provider_id=prov.id,
                        project_id=project_id,
                        evaluation_id=evaluation_id,
                        proposal_id=self._enc_str(proposal_id, aad=f"phist:{hist_id}:prop"),
                        status=self._enc_str(status, aad=f"phist:{hist_id}:status"),
                        tco_usd=self._enc_str(tco_usd, aad=f"phist:{hist_id}:tco"),
                        discard_codes_json=self._enc_str(
                            json.dumps(discard_codes), aad=f"phist:{hist_id}:codes"
                        ),
                        recorded_at=now_ts,
                    )
                )

            s.commit()
            s.refresh(prov)
            return self._serialize_provider(prov)

    def _serialize_provider(self, prov: ProviderRow) -> dict[str, Any]:
        contact = ""
        if prov.contact_enc:
            try:
                contact = _clean_field(
                    self.vault.decrypt_text(prov.contact_enc, aad=f"prov:{prov.id}")
                )
            except VaultError:
                contact = ""
        return {
            "provider_id": prov.id,
            "name": self._dec_str(prov.name, aad=f"prov:{prov.id}:name") or "Proveedor sin nombre",
            "rif": self._dec_str(prov.rif, aad=f"prov:{prov.id}:rif"),
            "city": self._dec_str(prov.city, aad=f"prov:{prov.id}:city"),
            "contact": contact,
            "total_participations": prov.total_participations,
            "valid_participations": prov.valid_participations,
            "discarded_participations": prov.discarded_participations,
            "prompt_injection_incidents": prov.prompt_injection_incidents,
            "arithmetic_incidents": prov.arithmetic_incidents,
            "overprice_incidents": prov.overprice_incidents,
            "other_discard_incidents": prov.other_discard_incidents,
            "last_seen_at": prov.last_seen_at,
            "alerts": compute_provider_alerts(prov),
        }

    def list_providers(self) -> list[dict[str, Any]]:
        with self.session() as s:
            rows = s.scalars(
                select(ProviderRow).order_by(ProviderRow.last_seen_at.desc())
            ).all()
            return [self._serialize_provider(r) for r in rows]

    def get_provider_detail(self, provider_id: str) -> dict[str, Any] | None:
        with self.session() as s:
            prov = s.get(ProviderRow, provider_id)
            if prov is None:
                return None
            history = s.scalars(
                select(ProviderHistoryRow)
                .where(ProviderHistoryRow.provider_id == provider_id)
                .order_by(ProviderHistoryRow.recorded_at.desc())
            ).all()
            proj_ids = {h.project_id for h in history if h.project_id}
            proj_names: dict[str, str] = {}
            if proj_ids:
                for p in s.scalars(
                    select(ProjectRow).where(ProjectRow.id.in_(proj_ids))
                ).all():
                    proj_names[p.id] = self._dec_str(p.name, aad=f"proj:{p.id}:name") or p.id
            data = self._serialize_provider(prov)
            data["history"] = []
            for h in history:
                raw_codes = self._dec_str(h.discard_codes_json, aad=f"phist:{h.id}:codes")
                try:
                    parsed_codes = json.loads(raw_codes) if raw_codes else []
                except json.JSONDecodeError:
                    parsed_codes = []
                tco_txt = self._dec_str(h.tco_usd, aad=f"phist:{h.id}:tco") or "0"
                data["history"].append(
                    {
                        "project_id": h.project_id,
                        "project_name": proj_names.get(h.project_id, h.project_id),
                        "evaluation_id": h.evaluation_id,
                        "proposal_id": self._dec_str(h.proposal_id, aad=f"phist:{h.id}:prop"),
                        "status": self._dec_str(h.status, aad=f"phist:{h.id}:status"),
                        "tco_usd": float(tco_txt),
                        "discard_codes": parsed_codes,
                        "recorded_at": h.recorded_at,
                    }
                )
            return data

    def create_provider(
        self,
        name: str,
        rif: str = "",
        city: str = "",
        contact: str = "",
    ) -> dict[str, Any]:
        """Crea o actualiza un proveedor en el directorio cifrado sin duplicar clave."""
        clean_name = _clean_field(name)
        clean_rif = _clean_field(rif)
        clean_city = _clean_field(city)
        clean_contact = _clean_field(contact)
        canonical = self.vault.blind_index(
            "provider_key", _normalize_provider_key(clean_rif, clean_name)
        )
        now_ts = now_caracas_iso()

        with self.session() as s:
            prov = s.scalar(
                select(ProviderRow).where(ProviderRow.canonical_key == canonical)
            )
            if prov is None:
                prov_id = uuid.uuid4().hex[:12]
                contact_enc = (
                    self.vault.encrypt_text(clean_contact, aad=f"prov:{prov_id}")
                    if clean_contact
                    else None
                )
                prov = ProviderRow(
                    id=prov_id,
                    canonical_key=canonical,
                    name=self._enc_str(clean_name, aad=f"prov:{prov_id}:name"),
                    rif=self._enc_str(clean_rif, aad=f"prov:{prov_id}:rif"),
                    city=self._enc_str(clean_city, aad=f"prov:{prov_id}:city"),
                    contact_enc=contact_enc,
                    last_seen_at=now_ts,
                )
                s.add(prov)
            else:
                if clean_name:
                    prov.name = self._enc_str(clean_name, aad=f"prov:{prov.id}:name")
                if clean_rif:
                    prov.rif = self._enc_str(clean_rif, aad=f"prov:{prov.id}:rif")
                if clean_city:
                    prov.city = self._enc_str(clean_city, aad=f"prov:{prov.id}:city")
                if clean_contact:
                    prov.contact_enc = self.vault.encrypt_text(
                        clean_contact, aad=f"prov:{prov.id}"
                    )
                prov.last_seen_at = now_ts
            s.commit()
            s.refresh(prov)
            return self._serialize_provider(prov)

    def update_provider(
        self,
        provider_id: str,
        name: str | None = None,
        rif: str | None = None,
        city: str | None = None,
        contact: str | None = None,
    ) -> dict[str, Any] | None:
        with self.session() as s:
            prov = s.get(ProviderRow, provider_id)
            if prov is None:
                return None
            if name is not None and _clean_field(name):
                prov.name = self._enc_str(_clean_field(name), aad=f"prov:{prov.id}:name")
            if rif is not None:
                prov.rif = self._enc_str(_clean_field(rif), aad=f"prov:{prov.id}:rif")
            if city is not None:
                prov.city = self._enc_str(_clean_field(city), aad=f"prov:{prov.id}:city")
            if contact is not None:
                clean_contact = _clean_field(contact)
                prov.contact_enc = (
                    self.vault.encrypt_text(clean_contact, aad=f"prov:{prov.id}")
                    if clean_contact
                    else None
                )
            s.commit()
            s.refresh(prov)
            return self._serialize_provider(prov)

    # --- Bitácora Inmutable Encadenada (SHA-256 + AES-256-GCM) ---
    def append_audit_log(
        self,
        username: str,
        role: str,
        action: str,
        resource_type: str,
        resource_id: str,
        details: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        ts = now_caracas_iso()
        details_json = json.dumps(
            details or {}, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        )
        details_enc = self.vault.encrypt_text(details_json, aad=f"audit:{action}")

        with self.session() as s:
            last_row = s.scalar(
                select(AuditLogRow).order_by(AuditLogRow.id.desc()).limit(1)
            )
            prev_hash = last_row.entry_hash if last_row is not None else GENESIS_HASH
            entry_hash = _compute_audit_hash(
                prev_hash=prev_hash,
                timestamp=ts,
                username=username,
                role=role,
                action=action,
                resource_type=resource_type,
                resource_id=resource_id,
                details_json=details_json,
            )
            row = AuditLogRow(
                timestamp=ts,
                username=username,
                role=role,
                action=action,
                resource_type=resource_type,
                resource_id=resource_id,
                details_enc=details_enc,
                prev_hash=prev_hash,
                entry_hash=entry_hash,
            )
            s.add(row)
            s.commit()
            s.refresh(row)
            return {
                "id": row.id,
                "timestamp": row.timestamp,
                "username": row.username,
                "role": row.role,
                "action": row.action,
                "resource_type": row.resource_type,
                "resource_id": row.resource_id,
                "details": details or {},
                "prev_hash": row.prev_hash,
                "entry_hash": row.entry_hash,
            }

    def verify_audit_chain(self) -> tuple[bool, list[dict[str, Any]]]:
        """Verifica la cadena SHA-256 completa y descifra los detalles auditados."""
        with self.session() as s:
            rows = s.scalars(select(AuditLogRow).order_by(AuditLogRow.id.asc())).all()
            expected_prev = GENESIS_HASH
            chain_valid = True
            entries: list[dict[str, Any]] = []

            for row in rows:
                if row.prev_hash != expected_prev:
                    chain_valid = False
                try:
                    details_json = self.vault.decrypt_text(
                        row.details_enc, aad=f"audit:{row.action}"
                    )
                    details = json.loads(details_json)
                except (VaultError, json.JSONDecodeError):
                    chain_valid = False
                    details_json = "{}"
                    details = {"error": "Fallo de descifrado en bitácora"}

                recomputed = _compute_audit_hash(
                    prev_hash=row.prev_hash,
                    timestamp=row.timestamp,
                    username=row.username,
                    role=row.role,
                    action=row.action,
                    resource_type=row.resource_type,
                    resource_id=row.resource_id,
                    details_json=details_json,
                )
                if recomputed != row.entry_hash:
                    chain_valid = False

                expected_prev = row.entry_hash
                entries.append(
                    {
                        "id": row.id,
                        "timestamp": row.timestamp,
                        "username": row.username,
                        "role": row.role,
                        "action": row.action,
                        "resource_type": row.resource_type,
                        "resource_id": row.resource_id,
                        "details": details,
                        "prev_hash": row.prev_hash,
                        "entry_hash": row.entry_hash,
                    }
                )
            return chain_valid, list(reversed(entries))

    def _issued_row_to_dict(self, row: IssuedDocumentRow) -> dict[str, Any]:
        summary: dict[str, Any] = {}
        try:
            summary = self.vault.decrypt_json(
                row.summary_enc, aad=f"issued:{row.seal_id}"
            )
        except VaultError:
            summary = {}
        return {
            "seal_id": row.seal_id,
            "evaluation_id": row.evaluation_id,
            "doc_type": row.doc_type,
            "pdf_sha256": row.pdf_sha256,
            "dossier_sha256": row.dossier_sha256,
            "signature_b64": row.signature_b64,
            "public_key_fingerprint": row.public_key_fingerprint,
            "issued_by": row.issued_by,
            "issued_at": row.issued_at,
            "summary": summary,
        }

    def record_issued_document(
        self,
        seal_data: dict[str, Any],
        pdf_sha256: str,
        issued_by: str,
        summary: dict[str, Any],
    ) -> dict[str, Any]:
        """Persiste el hash SHA-256, firma Ed25519 y resumen cifrado de un acta PDF emitida."""
        seal_id = str(seal_data["seal_id"])
        summary_enc = self.vault.encrypt_json(summary, aad=f"issued:{seal_id}")
        with self.session() as s:
            row = IssuedDocumentRow(
                seal_id=seal_id,
                evaluation_id=str(seal_data["evaluation_id"]),
                doc_type=str(seal_data["doc_type"]),
                pdf_sha256=pdf_sha256,
                dossier_sha256=str(seal_data["dossier_sha256"]),
                signature_b64=str(seal_data["signature_b64"]),
                public_key_fingerprint=str(seal_data.get("public_key_fingerprint") or ""),
                issued_by=issued_by,
                issued_at=str(seal_data["issued_at"]),
                summary_enc=summary_enc,
            )
            s.merge(row)
            s.commit()
        return {
            "seal_id": seal_id,
            "pdf_sha256": pdf_sha256,
            "issued_at": str(seal_data["issued_at"]),
        }

    def get_issued_document_by_seal(self, seal_id: str) -> dict[str, Any] | None:
        with self.session() as s:
            row = s.get(IssuedDocumentRow, seal_id)
            if row is None:
                return None
            return self._issued_row_to_dict(row)

    def get_issued_document_by_pdf_sha256(self, pdf_sha256: str) -> dict[str, Any] | None:
        with self.session() as s:
            row = s.scalar(
                select(IssuedDocumentRow)
                .where(IssuedDocumentRow.pdf_sha256 == pdf_sha256)
                .limit(1)
            )
            if row is None:
                return None
            return self._issued_row_to_dict(row)

    # --- Configuración cifrada del sistema ---
    def get_encrypted_setting(self, key: str) -> dict[str, Any] | None:
        with self.session() as s:
            row = s.get(SystemSettingRow, key)
            if row is None or not row.payload_enc:
                return None
            try:
                raw_json = self.vault.decrypt_text(row.payload_enc, aad=f"setting:{key}")
                data = json.loads(raw_json)
            except (VaultError, json.JSONDecodeError):
                return None
            if not isinstance(data, dict):
                return None
            data["_updated_by"] = row.updated_by
            data["_updated_at"] = row.updated_at
            return data

    def save_encrypted_setting(
        self, key: str, data: dict[str, Any], updated_by: str
    ) -> dict[str, Any]:
        ts = now_caracas_iso()
        clean_data = {k: v for k, v in data.items() if not str(k).startswith("_")}
        payload_enc = self.vault.encrypt_text(
            json.dumps(clean_data, ensure_ascii=False),
            aad=f"setting:{key}",
        )
        with self.session() as s:
            existing = s.get(SystemSettingRow, key)
            if existing is None:
                existing = SystemSettingRow(
                    key=key,
                    payload_enc=payload_enc,
                    updated_by=updated_by,
                    updated_at=ts,
                )
                s.add(existing)
            else:
                existing.payload_enc = payload_enc
                existing.updated_by = updated_by
                existing.updated_at = ts
            s.commit()
        return {"key": key, "updated_by": updated_by, "updated_at": ts}

    def delete_setting(self, key: str) -> bool:
        with self.session() as s:
            existing = s.get(SystemSettingRow, key)
            if existing is None:
                return False
            s.delete(existing)
            s.commit()
            return True
