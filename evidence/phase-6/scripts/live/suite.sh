#!/bin/sh
# The whole Tortoise suite in one prepared session. PostgreSQL lives on
# the boot disk, so a return has to bring back both memory and disk.
set -eu
export PATH=/opt/python/bin:/opt/pg/bin:/bin:/usr/bin:/sbin:/usr/sbin
export PYTHONDONTWRITEBYTECODE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
export PYTHONPATH=/opt/mulligan:/opt/site
export PGHOST=/opt/db PGUSER=suite PGPORT=5432
export TORTOISE_TEST_DB='asyncpg://suite@:5432/test_{}?host=/opt/db'
export TORTOISE_TEST_MODULES=tests.testmodels
export MULLIGAN_SESSION=/tmp/session.sock
export TZ=UTC
cd /opt/orm
if ! test -s /opt/db/data/postmaster.pid; then
    python3.13 /opt/work/db.py >/tmp/db-start 2>&1 || { cat /tmp/db-start; exit 1; }
fi
python3.13 -m pytest -p mulligan.plugin -p no:cacheprovider -p pytest_asyncio.plugin -q \
  --mulligan-listen "$MULLIGAN_SESSION" --ignore=tests/benchmarks tests >/tmp/pytest.log 2>&1 &
server=$!
until test -s /tmp/session.ready; do
    kill -0 "$server" || { tail -40 /tmp/pytest.log; exit 1; }
    sleep 0.03
done
sync
until test -f /tmp/begin -o -f /tmp/plain; do sleep 0.05; done
if test -f /tmp/plain; then
    # No mark and no scratch disk. One process runs the entire order.
    cut -d' ' -f1 /proc/uptime >/opt/work/started
    /mulligan-agent request "$MULLIGAN_SESSION" "$(cat /tmp/plain)" >/opt/work/result
    cut -d' ' -f1 /proc/uptime >/opt/work/ended
    wait "$server"
else
    /mulligan-agent serve
    /mulligan-agent request "$MULLIGAN_SESSION" stop
    wait "$server"
fi
echo done >/tmp/finished
exec sleep 3600
