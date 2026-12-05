-- Telalaki database bootstrap (DOC-09 §9). Run ONCE per environment by a superuser/DBA,
-- before the first migration. Local development runs it automatically
-- (infra/docker/postgres/10-roles.sh). Staging/production: run with psql, passwords from
-- the secret manager, never typed into shell history:
--   psql -v db=telalaki -v migrator_pw=... -v app_pw=... -f bootstrap-roles.sql
\set ON_ERROR_STOP on

-- Login roles without any elevated attribute. NOINHERIT: no privileges via role membership.
CREATE ROLE telalaki_migrator LOGIN PASSWORD :'migrator_pw'
  NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS NOINHERIT;
CREATE ROLE telalaki_app LOGIN PASSWORD :'app_pw'
  NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS NOINHERIT;

-- Nobody else may connect or create temporary tables; only the two roles may connect.
REVOKE ALL ON DATABASE :"db" FROM PUBLIC;
GRANT CONNECT ON DATABASE :"db" TO telalaki_migrator, telalaki_app;

-- Schema: only the migrator creates objects; the app may only use them.
REVOKE ALL ON SCHEMA public FROM PUBLIC;
GRANT USAGE, CREATE ON SCHEMA public TO telalaki_migrator;
GRANT USAGE ON SCHEMA public TO telalaki_app;

-- Tables the migrator creates get runtime data rights for the app by default. Exceptions
-- (append-only tables, alembic_version) are applied in migrations through
-- telalaki.core.db_grants and verified by tests/integration/test_db_permissions.py.
-- TRUNCATE, REFERENCES and TRIGGER are never granted.
ALTER DEFAULT PRIVILEGES FOR ROLE telalaki_migrator IN SCHEMA public
  GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO telalaki_app;
ALTER DEFAULT PRIVILEGES FOR ROLE telalaki_migrator IN SCHEMA public
  GRANT USAGE, SELECT ON SEQUENCES TO telalaki_app;

-- Extensions need superuser rights, so they are created here, not in migrations.
CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS citext;
CREATE EXTENSION IF NOT EXISTS pg_trgm;
