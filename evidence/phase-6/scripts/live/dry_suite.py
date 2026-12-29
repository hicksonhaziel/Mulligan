"""One plain order of the whole suite in QEMU, without Virtax or a mark."""

import json
import sys
from pathlib import Path

from dry import boot
from suite import check, order


def main(kernel, alpine, bundle, seed, target, collected):
    names = json.loads(Path(collected).read_text())
    # An order name, or test numbers such as 182+164+169 or 169+.
    if "+" in seed:
        wanted = [int(n) for n in seed.split("+") if n]
    else:
        wanted = order(names, seed)
    text = json.dumps({"tests": wanted}, separators=(",", ":"))
    raw = boot(
        Path(kernel),
        Path(alpine),
        Path(bundle),
        f"""echo '{text}' >/tmp/plain
/bin/sh /opt/work/suite.sh &
until test -s /tmp/finished; do kill -0 $!; sleep 0.5; done
echo NAMES
cat /tmp/session.ready
echo
echo RESULT
tail -n 1 /opt/work/result
echo
cat /opt/work/started /opt/work/ended
df -m / | tail -n 1
echo TIMES
""",
        disk="4G",
        limit=1500,
    )
    assert names == json.loads(raw.split(b"NAMES\n")[1].splitlines()[0])
    lines = raw.split(b"RESULT\n")[1].split(b"TIMES")[0].splitlines()
    events = check(json.loads(lines[0]), wanted, names)
    Path(target).write_text(json.dumps(events))
    tally = {}
    for e in events:
        tally[e["outcome"]] = tally.get(e["outcome"], 0) + 1
    begin, end, disk = [line.decode() for line in lines[1:] if line.strip()]
    print("order", seed, tally, "seconds", float(end) - float(begin), "disk", disk)


if __name__ == "__main__":
    main(*sys.argv[1:])
