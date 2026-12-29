"""Run the planted and reduced orders in plain QEMU before using a mark."""

import json
import sys
from pathlib import Path

from dry import boot
from hunt import inspect

orders = [
    ([501], 0, "passed"),
    ([*range(1, 501), 501], 0, "failed"),
    ([502], 0, "passed"),
    ([14, 502], 0, "passed"),
    ([404, 502], 0, "passed"),
    ([14, 404, 502], 0, "failed"),
    ([503], 0, "passed"),
    ([503], 1, "failed"),
    ([504], 0, "passed"),
    ([507], 0, "passed"),
    ([506, 507], 0, "failed"),
    ([510], 0, "passed"),
    ([508, 509, 510], 0, "failed"),
    ([513], 0, "passed"),
    ([511, 512, 513], 0, "error"),
    ([512, 513], 0, "passed"),
    ([511, 513], 0, "passed"),
    ([505], 0, "passed"),
    ([514, 577], 0, "passed"),
    ([404, 501], 0, "failed"),
]


def main(kernel, alpine, bundle):
    script = """timeout 10 sh -c 'until test -f /tmp/begin; do sleep 0.05; done' &
touch /tmp/begin
wait
cat /proc/sys/kernel/random/boot_id >/tmp/bootid
test -s /tmp/bootid
cd /opt/orm
"""
    for idx, (seq, schedule, _) in enumerate(orders):
        request = json.dumps(
            {"tests": seq, "schedule": schedule}, separators=(",", ":")
        )
        script += f"""rm -f /tmp/session.ready /tmp/session.sock
echo trial-{idx}
/bin/sh /opt/work/orm.sh '{request}'
echo PACKET
tail -n1 /tmp/result
echo
"""
        if 404 in seq and idx != len(orders) - 1:
            script += "PGUSER=suite PGHOST=/tmp/db-local /opt/pg/bin/createdb planted\n"
    script += """
rm -f /tmp/session.ready /tmp/session.sock
/bin/sh /opt/work/orm.sh stop
test "$(cat /tmp/result)" = stopped
timeout 15 sh -c "until test -s /tmp/session.ready; do sleep 0.05; done"
test -s /tmp/session.ready && sync
timeout 10 sh -c "until test -f /tmp/running; do sleep 0.05; done"
echo disposable > /opt/work/orphan && sync && test "$(cat /opt/work/orphan)" = disposable
cat /tmp/session.ready >/dev/null
"""
    raw = boot(kernel, alpine, bundle, script)
    replies = raw.split(b"PACKET\n")[1:]
    assert len(replies) == len(orders)
    for chunk, (indices, _, expected) in zip(replies, orders):
        data = json.loads(chunk.splitlines()[0])
        actual = [e["outcome"] for e in data]
        assert inspect(chunk.splitlines()[0], indices) == (expected != "passed")
        print(
            indices if len(indices) < 10 else "all 500 then victim",
            actual[-3:],
            flush=True,
        )
        assert [e["index"] for e in data] == indices
        assert actual == [
            *("skipped" if n == 511 else "passed" for n in indices[:-1]),
            expected,
        ], str(data)[-1200:]

    print("teardown complete")


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
