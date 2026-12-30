#!/bin/sh
# Five ways to ruin a guest, and a check that finds nothing ruined. Each
# scene confirms its damage with shell builtins, since the tools may be gone.
export PATH=/opt/pg/bin:/bin:/usr/bin:/sbin:/usr/sbin PGHOST=/opt/db PGUSER=suite PGPORT=5432
case $1 in
    rm)
        rm -rf /* >/dev/null 2>&1
        test ! -e /etc/passwd && test ! -e /bin/busybox && test ! -e /opt/db/data && echo "files are gone"
        ;;
    drop)
        psql -qd suite -c "DROP DATABASE shop" && sync
        psql -qd shop -c "SELECT 1" >/dev/null 2>&1 || echo "database is gone"
        ;;
    kill)
        # Dead children can stay in the process table, so ask the server.
        pkill -9 postgres
        sleep 0.2
        psql -qd shop -c "SELECT 1" >/dev/null 2>&1 || echo "server is gone"
        ;;
    panic)
        echo c >/proc/sysrq-trigger
        sleep 30
        ;;
    reboot)
        reboot -f
        sleep 30
        ;;
    check*)
        set -eu
        echo 3 >/proc/sys/vm/drop_caches
        psql -Atqd shop -c "SELECT count(*), sum(id), md5(string_agg(code, '' ORDER BY id)) FROM orders"
        sha256sum /root/known | cut -c1-64
        psql -qd shop -c "INSERT INTO orders VALUES (0, 'left by the check')"
        ;;
esac
