#!/usr/bin/env bash
# ShortDram Studio v1.0 — 一键启动脚本（macOS / Linux / Git Bash）
#
# 用法：
#   ./dev.sh              # 同时启动后端(8000) + 前端(5173)
#   ./dev.sh backend      # 仅启动后端
#   ./dev.sh frontend     # 仅启动前端
#   ./dev.sh migrate      # 执行迁移后启动两端
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TARGET="${1:-all}"

resolve_python() {
  local dir="$1"
  if [ -x "$dir/.venv/bin/python" ]; then echo "$dir/.venv/bin/python"; return; fi
  if [ -x "$ROOT/.venv/bin/python" ]; then echo "$ROOT/.venv/bin/python"; return; fi
  echo "python3"
}

start_backend() {
  local py
  py="$(resolve_python "$ROOT/backend")"
  cd "$ROOT/backend"
  if [ ! -f .env ]; then
    cp .env.example .env
    echo "已从 .env.example 生成 backend/.env"
  fi
  if [ "$TARGET" = "migrate" ]; then
    "$py" -m alembic upgrade head
  fi
  echo "启动 FastAPI： http://127.0.0.1:8000  (文档 /api/docs)"
  exec "$py" -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
}

start_frontend() {
  cd "$ROOT/frontend"
  if [ ! -d node_modules ]; then
    npm install
  fi
  echo "前端地址： http://127.0.0.1:5173"
  exec npm run dev
}

case "$TARGET" in
  backend) start_backend ;;
  frontend) start_frontend ;;
  migrate)
    start_backend
    ;;
  all)
    (start_backend) &
    BACKEND_PID=$!
    trap 'kill $BACKEND_PID 2>/dev/null || true' EXIT
    start_frontend
    ;;
  *)
    echo "未知参数：$TARGET（可用：all | backend | frontend | migrate）" >&2
    exit 1
    ;;
esac
