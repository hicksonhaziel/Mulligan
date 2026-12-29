#!/bin/sh
set -eu
export PATH=/opt/python/bin:/bin:/usr/bin:/sbin:/usr/sbin
export PYTHONDONTWRITEBYTECODE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
export PYTHONPATH=/opt/mulligan:/opt/site
export MULLIGAN_SESSION=/tmp/session.sock
cd /opt/work
/opt/python/bin/python3.13 -m pytest -p mulligan.plugin -p no:cacheprovider -q --mulligan-listen "$MULLIGAN_SESSION" cases.py >/tmp/pytest.log 2>&1 &
server=$!
until test -s /tmp/session.ready; do
    kill -0 "$server" || { cat /tmp/pytest.log; exit 1; }
    sleep 0.02
done
sync
if test "$#" -gt 0; then
    /mulligan-agent request "$MULLIGAN_SESSION" "$1" >/tmp/result
    wait "$server"
    exit 0
fi
/mulligan-agent serve
/mulligan-agent request "$MULLIGAN_SESSION" stop
wait "$server"
test -f teardown
echo done >/tmp/finished
exec sleep 3600
