"""Autenticación JWT, hash Bcrypt y control de acceso por roles (RBAC)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Iterable

import bcrypt
from fastapi import HTTPException, Request, status
from jose import JWTError, jwt

from app.config import Settings, get_settings
from app.db.database import PlatformDatabase

ROLES = ("cargador", "evaluador", "aprobador", "auditor")
JWT_ALGORITHM = "HS256"
AUTH_COOKIE_NAME = "ps_access_token"

ROLE_LABELS = {
    "cargador": "Cargador de Documentos",
    "evaluador": "Evaluador Técnico-Financiero",
    "aprobador": "Comité Aprobador",
    "auditor": "Auditor (Solo Lectura)",
}

DEFAULT_USERS: tuple[tuple[str, str, str, str], ...] = (
    ("cargador", "Operador de Recepción", "cargador", "Cargador2026!"),
    ("evaluador", "Evaluador Técnico-Financiero", "evaluador", "Evaluador2026!"),
    ("aprobador", "Presidencia del Comité", "aprobador", "Aprobador2026!"),
    ("auditor", "Auditoría Interna", "auditor", "Auditor2026!"),
)

_PLACEHOLDER_JWT = "reemplazar-secreto-jwt-seguro"


@dataclass(frozen=True)
class AuthenticatedUser:
    """Identidad autenticada extraída del JWT o modo demo compatible."""

    username: str
    full_name: str
    role: str
    authenticated: bool = True


def hash_password(plain_password: str) -> str:
    """Genera hash Bcrypt salado de la contraseña."""
    salt = bcrypt.gensalt(rounds=10)
    return bcrypt.hashpw(plain_password.encode("utf-8"), salt).decode("ascii")


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verifica una contraseña plana contra su hash Bcrypt."""
    try:
        return bcrypt.checkpw(
            plain_password.encode("utf-8"), password_hash.encode("ascii")
        )
    except ValueError:
        return False


def resolve_jwt_secret(settings: Settings | None = None) -> str:
    """Retorna el secreto JWT configurado o genera uno seguro en memoria."""
    cfg = settings or get_settings()
    raw = (cfg.jwt_secret_key or "").strip()
    if not raw or raw == _PLACEHOLDER_JWT:
        if not hasattr(resolve_jwt_secret, "_ephemeral"):
            resolve_jwt_secret._ephemeral = os.urandom(32).hex()  # type: ignore[attr-defined]
        return resolve_jwt_secret._ephemeral  # type: ignore[attr-defined]
    return raw


def create_access_token(
    username: str,
    full_name: str,
    role: str,
    secret_key: str,
    expires_minutes: int = 480,
) -> str:
    """Firma un token JWT HS256 con expiración."""
    now = datetime.now(timezone.utc)
    payload = {
        "sub": username,
        "name": full_name,
        "role": role,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=expires_minutes)).timestamp()),
    }
    return jwt.encode(payload, secret_key, algorithm=JWT_ALGORITHM)


def decode_access_token(token: str, secret_key: str) -> AuthenticatedUser:
    """Valida el token JWT y construye AuthenticatedUser."""
    try:
        payload = jwt.decode(token, secret_key, algorithms=[JWT_ALGORITHM])
    except JWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token de sesión inválido o expirado.",
        ) from exc

    username = str(payload.get("sub", ""))
    role = str(payload.get("role", ""))
    full_name = str(payload.get("name", username))
    if not username or role not in ROLES:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token sin rol válido.",
        )
    return AuthenticatedUser(
        username=username, full_name=full_name, role=role, authenticated=True
    )


def seed_default_users(db: PlatformDatabase) -> None:
    """Siembra los 4 perfiles RBAC base de forma idempotente."""
    for username, full_name, role, raw_pwd in DEFAULT_USERS:
        if db.get_user_by_username(username) is None:
            db.upsert_user(
                username=username,
                full_name=full_name,
                role=role,
                password_hash=hash_password(raw_pwd),
            )


def authenticate_user(
    db: PlatformDatabase, username: str, password: str
) -> AuthenticatedUser | None:
    """Autentica credenciales contra SQLite."""
    row = db.get_user_by_username(username.strip())
    if row is None or not verify_password(password, row.password_hash):
        return None
    return AuthenticatedUser(
        username=row.username,
        full_name=row.full_name,
        role=row.role,
        authenticated=True,
    )


def resolve_request_user(
    request: Request,
    required_roles: Iterable[str] | None = None,
    require_auth: bool = True,
) -> AuthenticatedUser:
    """Extrae el usuario del header Authorization Bearer o cookie HttpOnly y valida permisos RBAC."""
    auth_header = request.headers.get("Authorization", "").strip()
    cookie_token = (request.cookies.get(AUTH_COOKIE_NAME) or "").strip()
    secret = request.app.state.jwt_secret

    token = ""
    if auth_header.lower().startswith("bearer "):
        token = auth_header.split(" ", 1)[1].strip()
    elif cookie_token:
        token = cookie_token

    if token:
        user = decode_access_token(token, secret)
    else:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Autenticación requerida (Bearer JWT).",
        )

    if required_roles is not None:
        allowed = set(required_roles)
        if user.role not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=(
                    f"Permiso denegado para rol '{user.role}'. "
                    f"Se requiere: {', '.join(sorted(allowed))}."
                ),
            )
    return user
