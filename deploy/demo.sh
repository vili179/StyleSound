#!/bin/sh
# Start the PostgreSQL that is built into the demo image, then the web server.
set -eu
# Replaces any address left in the host's settings from when the database was a separate service.
export DATABASE_URL="postgresql:///stylesound?host=/tmp"
# A container that was stopped abruptly leaves this behind.
rm -f "$PGDATA/postmaster.pid"
pg_ctl start --wait --log /tmp/postgres.log || { cat /tmp/postgres.log; exit 1; }
exec uvicorn --factory stylesound.api:from_environment --host 0.0.0.0 --port "${PORT:-8000}"
