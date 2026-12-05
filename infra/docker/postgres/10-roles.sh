#!/bin/sh
# Creates the application roles from DOC-09 §9 on first start of the local database.
# telalaki_migrator: DDL (migration job only). telalaki_app: DML only.
set -eu
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
  -v migrator_pw="$TELALAKI_MIGRATOR_PASSWORD" -v app_pw="$TELALAKI_APP_PASSWORD" <<'SQL'
CREATE ROLE telalaki_migrator LOGIN PASSWORD :'migrator_pw';
CREATE ROLE telalaki_app LOGIN PASSWORD :'app_pw';
GRANT CONNECT ON DATABASE telalaki TO telalaki_migrator, telalaki_app;
GRANT USAGE, CREATE ON SCHEMA public TO telalaki_migrator;
GRANT USAGE ON SCHEMA public TO telalaki_app;
-- Tables created later by the migrator are usable by the app (DML only).
ALTER DEFAULT PRIVILEGES FOR ROLE telalaki_migrator IN SCHEMA public
  GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO telalaki_app;
ALTER DEFAULT PRIVILEGES FOR ROLE telalaki_migrator IN SCHEMA public
  GRANT USAGE, SELECT ON SEQUENCES TO telalaki_app;
-- Extensions need superuser; create them here so the migrator can rely on them.
CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS citext;
CREATE EXTENSION IF NOT EXISTS pg_trgm;
SQL
