#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

if [ ! -x backend/.venv/bin/python ]; then
  echo "Backend environment missing. Rebuild the Codespace or run the setup task."
  exit 1
fi
if [ ! -d frontend/node_modules ]; then
  echo "Frontend dependencies missing. Rebuild the Codespace or run npm install in frontend."
  exit 1
fi

mkdir -p "$ROOT/backend/data"
(
  cd "$ROOT/backend"
  NEURAL_STUDIO_PREVIEW_ONLY=1 .venv/bin/python -m uvicorn app:app --host 0.0.0.0 --port 8000
) > /tmp/neural-studio-backend.log 2>&1 &
echo $! > /tmp/neural-studio-backend.pid

(
  cd "$ROOT/frontend"
  npm run dev -- --host 0.0.0.0
) > /tmp/neural-studio-frontend.log 2>&1 &
echo $! > /tmp/neural-studio-frontend.pid

echo "Neural Studio phone preview started."
echo "Frontend: port 5173"
echo "Backend logs: /tmp/neural-studio-backend.log"
echo "Frontend logs: /tmp/neural-studio-frontend.log"
