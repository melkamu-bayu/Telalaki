#!/bin/sh
# Local development: runs the shared bootstrap (infra/db/bootstrap-roles.sql) on the first
# start of the database volume. Passwords come from infra/docker/.env (`make env`).
set -eu
psql --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" --no-psqlrc \
  -v db="$POSTGRES_DB" \
  -v migrator_pw="$TELALAKI_MIGRATOR_PASSWORD" \
  -v app_pw="$TELALAKI_APP_PASSWORD" \
  -f /telalaki-db/bootstrap-roles.sql
