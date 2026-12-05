#!/usr/bin/env bash
# Старт на Render (и локально): схема + лёгкие миграции, затем uvicorn на $PORT.
set -euo pipefail

PORT="${PORT:-8000}"

echo "[start] init db"
python -m app.db.init_db

echo "[start] migrations"
python -m app.db.migrate

echo "[start] uvicorn on 0.0.0.0:${PORT}"
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT}"
