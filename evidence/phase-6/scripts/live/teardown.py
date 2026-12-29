"""Replay the slow marker and an incorrect marker in plain Alpine."""

import sys
from pathlib import Path

from dry import boot

script = """
check() {
    timeout "$1" sh -c "until test -s /tmp/finished; do sleep 0.05; done" && test "$(cat /tmp/finished)" = done
}
(sleep 18; echo done >/tmp/finished) &
pid=$!
check 15 && exit 1 || result=$?
echo "MARKER first deadline status $result"
test "$result" = 143
check 60
wait "$pid"
echo "MARKER slow teardown accepted"
echo wrong >/tmp/finished
if check 60; then exit 1; fi
echo "MARKER wrong value refused"
"""
raw = boot(*map(Path, sys.argv[1:]), script)
for line in raw.splitlines():
    if line.startswith(b"MARKER "):
        print(line.decode())
