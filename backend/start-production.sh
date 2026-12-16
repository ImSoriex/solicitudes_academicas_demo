#!/bin/sh
set -eu

attempt=1
max_attempts="${STARTUP_MAX_ATTEMPTS:-24}"
retry_seconds="${STARTUP_RETRY_SECONDS:-5}"

while true; do
  if alembic upgrade head && python -m app.seed; then
    break
  fi

  if [ "$attempt" -ge "$max_attempts" ]; then
    echo "No se pudieron preparar la base y los datos demo tras $attempt intentos." >&2
    exit 1
  fi

  echo "Dependencias todavía no disponibles; reintento $attempt/$max_attempts en ${retry_seconds}s." >&2
  attempt=$((attempt + 1))
  sleep "$retry_seconds"
done

exec uvicorn app.main:app \
  --host 0.0.0.0 \
  --port "${PORT:-8000}"
