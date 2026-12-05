#!/bin/sh
# Runs the reference schema (DOC-09) on a throwaway PostgreSQL 16 + PostGIS server.
# Any SQL error stops psql (ON_ERROR_STOP) and fails this script.
set -eu
export PGDATA=/tmp/pgdata
gosu postgres initdb -U postgres --auth=trust >/dev/null
gosu postgres pg_ctl -o "-c listen_addresses=''" -w start >/dev/null
gosu postgres createdb -U postgres telalaki
gosu postgres psql -U postgres -d telalaki -v ON_ERROR_STOP=1 -q -X -f /schema/schema.sql
TABLES=$(gosu postgres psql -U postgres -d telalaki -tA -c "SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace WHERE n.nspname = 'public' AND c.relkind IN ('r','p') AND NOT c.relispartition AND c.relname <> 'spatial_ref_sys'")
echo "schema.sql OK: $TABLES base tables"
test "$TABLES" -ge 72
