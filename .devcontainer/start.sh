#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

mkdir -p "$ROOT/backend/data" /tmp

if curl -fsS http://127.0.0.1:8000/api/health >/dev/null 2>&1; then
  echo "Neural Studio backend is already running."
else
  (
    cd "$ROOT/backend"
    nohup env NEURAL_STUDIO_PREVIEW_ONLY=1 .venv/bin/python -m uvicorn app:app --host 0.0.0.0 --port 8000       > /tmp/neural-studio-backend.log 2>&1 < /dev/null &
    echo $! > /tmp/neural-studio-backend.pid
  )
fi

if curl -fsS http://127.0.0.1:5173 >/dev/null 2>&1; then
  echo "Neural Studio frontend is already running."
else
  (
    cd "$ROOT/frontend"
    nohup npm run dev -- --host 0.0.0.0       > /tmp/neural-studio-frontend.log 2>&1 < /dev/null &
    echo $! > /tmp/neural-studio-frontend.pid
  )
fi

for attempt in $(seq 1 30); do
  if curl -fsS http://127.0.0.1:8000/api/health >/dev/null 2>&1 &&
     curl -fsS http://127.0.0.1:5173 >/dev/null 2>&1; then
    echo "Neural Studio is ready. Open forwarded port 5173."
    exit 0
  fi
  sleep 1
done

echo "Neural Studio did not become ready. Check:"
echo "  /tmp/neural-studio-backend.log"
echo "  /tmp/neural-studio-frontend.log"
exit 1
