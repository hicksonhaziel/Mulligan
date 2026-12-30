#!/bin/sh
# A guest worth destroying: a database with known rows and a known file.
set -eu
export PATH=/opt/python/bin:/opt/pg/bin:/bin:/usr/bin:/sbin:/usr/sbin
export PYTHONDONTWRITEBYTECODE=1 PGHOST=/opt/db PGUSER=suite PGPORT=5432
python3.13 /opt/work/db.py >/tmp/db-start 2>&1 || { cat /tmp/db-start; exit 1; }
createdb shop
psql -qd shop -c "CREATE TABLE orders AS SELECT n AS id, md5(n::text) AS code FROM generate_series(1, 5000) n"
psql -qd shop -c CHECKPOINT
seq 1 100000 >/root/known
sync
echo ready >/tmp/heavy-ready
exec /mulligan-agent serve
