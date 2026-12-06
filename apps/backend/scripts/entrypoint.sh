#!/bin/sh
# Selects the process type from TELALAKI_PROCESS (DOC-20 §6).
set -eu
case "${TELALAKI_PROCESS:-api}" in
  api)       exec uvicorn telalaki.entrypoints.api:create_app --factory --host 0.0.0.0 --port 8000 --proxy-headers --no-server-header ;;
  realtime)  exec uvicorn telalaki.entrypoints.realtime:create_app --factory --host 0.0.0.0 --port 8001 --proxy-headers --no-server-header ;;
  worker)    exec celery -A telalaki.entrypoints.worker worker -Q default,dispatch,notifications,payments,reports --loglevel INFO ;;
  scheduler) exec celery -A telalaki.entrypoints.worker beat --loglevel INFO --schedule /tmp/celerybeat-schedule ;;
  migrate)   exec alembic -c /app/alembic.ini upgrade head ;;
  *) echo "Unknown TELALAKI_PROCESS: ${TELALAKI_PROCESS}" >&2; exit 64 ;;
esac
