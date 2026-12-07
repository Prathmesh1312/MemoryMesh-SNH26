#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

export KMP_DUPLICATE_LIB_OK=TRUE
export OMP_NUM_THREADS=1
export HF_HUB_DISABLE_XET=1
export NO_PROXY="${NO_PROXY:+$NO_PROXY,}127.0.0.1,localhost"

if [[ ! -x "$ROOT_DIR/backend/.venv/bin/uvicorn" ]]; then
  echo "[MemoryMesh] Missing backend virtualenv at backend/.venv."
  echo "  Run: uv venv backend/.venv --python 3.12 && uv pip install --python backend/.venv/bin/python -e backend"
  exit 1
fi

if [[ ! -d "$ROOT_DIR/frontend/node_modules" ]]; then
  echo "[MemoryMesh] Missing frontend/node_modules. Installing via npm..."
  (cd "$ROOT_DIR/frontend" && npm install)
fi

UVICORN_PID=""
VITE_PID=""

cleanup() {
  echo ""
  echo "[MemoryMesh] Shutting down backend and frontend..."
  if [[ -n "$VITE_PID" ]] && kill -0 "$VITE_PID" 2>/dev/null; then
    pkill -P "$VITE_PID" 2>/dev/null || true
    kill "$VITE_PID" 2>/dev/null || true
    wait "$VITE_PID" 2>/dev/null || true
  fi
  if [[ -n "$UVICORN_PID" ]] && kill -0 "$UVICORN_PID" 2>/dev/null; then
    pkill -P "$UVICORN_PID" 2>/dev/null || true
    kill "$UVICORN_PID" 2>/dev/null || true
    wait "$UVICORN_PID" 2>/dev/null || true
  fi
  echo "[MemoryMesh] Clean shutdown complete."
}

trap cleanup INT TERM EXIT

echo "================================================================"
echo "  MemoryMesh (SNH-AI-03) — Bi-Temporal AI Memory Engine"
echo "================================================================"
echo "  Frontend UI:     http://localhost:5173"
echo "  API Docs:        http://localhost:8000/docs"
echo "  Health Check:    http://localhost:8000/api/health"
echo "  Press Ctrl+C to stop both servers."
echo "================================================================"
echo ""

"$ROOT_DIR/backend/.venv/bin/uvicorn" app.main:app \
  --app-dir "$ROOT_DIR/backend" \
  --host 127.0.0.1 \
  --port 8000 &
UVICORN_PID=$!

(
  cd "$ROOT_DIR/frontend"
  exec npm run dev -- --host 127.0.0.1 --port 5173
) &
VITE_PID=$!

wait "$UVICORN_PID" "$VITE_PID"
