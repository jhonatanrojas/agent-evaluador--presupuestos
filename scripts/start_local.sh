#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

if [[ ! -f .env && -f .env.example ]]; then
  cp .env.example .env
  VAULT_KEY="$(python3 -c 'import os; print(os.urandom(32).hex())')"
  JWT_KEY="$(python3 -c 'import os; print(os.urandom(32).hex())')"
  sed -i "s|^VAULT_MASTER_KEY=.*|VAULT_MASTER_KEY=${VAULT_KEY}|" .env
  sed -i "s|^JWT_SECRET_KEY=.*|JWT_SECRET_KEY=${JWT_KEY}|" .env
  echo "[INFO] Archivo .env creado con claves aleatorias de 256 bits."
fi

if [[ ! -x .venv/bin/uvicorn ]]; then
  echo "[ERROR] No se encontró .venv. Instala dependencias con: uv venv .venv && uv pip install --python .venv/bin/python -r backend/requirements.txt"
  exit 1
fi

PYTHONPATH="$ROOT_DIR/backend" "$ROOT_DIR/.venv/bin/uvicorn" app.main:app --host 127.0.0.1 --port 8000 --reload &
BACK_PID=$!

cleanup() {
  kill "$BACK_PID" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

echo "[OK] Backend escuchando en http://127.0.0.1:8000"
echo "[OK] Iniciando Frontend Vite en http://127.0.0.1:5173"
cd "$ROOT_DIR/frontend"
npm run dev
