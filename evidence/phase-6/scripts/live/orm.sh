#!/bin/sh
set -eu
export PATH=/opt/python/bin:/opt/pg/bin:/bin:/usr/bin:/sbin:/usr/sbin
export PYTHONDONTWRITEBYTECODE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
export PYTHONPATH=/opt/mulligan:/opt/site
export PGHOST=/tmp/db-local PGUSER=suite PGPORT=5432
export TORTOISE_TEST_DB='asyncpg://suite@:5432/test_{}?host=/tmp/db-local'
export TORTOISE_TEST_MODULES=tests.testmodels
export MULLIGAN_SESSION=/tmp/session.sock
export TZ=UTC
cd /opt/orm
if ! test -s /tmp/db-local/data/postmaster.pid; then
    python3.13 /opt/work/db.py >/tmp/db-start 2>&1 || { cat /tmp/db-start; exit 1; }
fi
python3.13 -m pytest -p mulligan.plugin -p no:cacheprovider -p pytest_asyncio.plugin -q \
  --mulligan-listen "$MULLIGAN_SESSION" planted.py \
  tests/cli/test_cli.py::test_migrate_accepts_dotted_target \
  tests/cli/test_cli.py::test_init_creates_migrations_package \
  tests/backends/test_postgres.py::test_explain_format_yaml \
  tests/backends/test_postgres.py::test_schema \
  tests/backends/test_postgres.py::test_explain_costs \
  tests/test_query_api.py::test_rows_affected_select_sqlite \
  tests/test_query_api.py::test_execute_pypika_empty_result \
  tests/test_query_api.py::test_rows_affected_update waits.py >/tmp/pytest.log 2>&1 &
server=$!
until test -s /tmp/session.ready; do
    kill -0 "$server" || { tail -40 /tmp/pytest.log; exit 1; }
    sleep 0.03
done
sync
if test "$#" -gt 0; then
    /mulligan-agent request "$MULLIGAN_SESSION" "$1" >/tmp/result
    wait "$server"
    exit 0
fi
until test -f /tmp/begin; do sleep 0.05; done
/mulligan-agent serve
/mulligan-agent request "$MULLIGAN_SESSION" stop
wait "$server"
echo done >/tmp/finished
exec sleep 3600
