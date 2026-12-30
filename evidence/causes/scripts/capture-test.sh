#!/bin/bash
# Offline control. A normal final stop retires its VMM log.
set -euo pipefail
cd "$(dirname "$0")"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
export CAPTURE=$tmp REAL_VX=$tmp/client
mkdir "$tmp/logs"
echo 'job rewound job=1' >"$tmp/logs/one.log"
cat >"$REAL_VX" <<'CLIENT'
#!/bin/bash
case "$2" in
    exec) echo guest ;;
    stop) rm "$CAPTURE/logs/one.log"; echo stop ;;
esac
CLIENT
chmod +x "$REAL_VX"
sed "s|/run/virtax/vmm|$tmp/logs|g" watch.sh >"$tmp/watcher"
bash "$tmp/watcher" machine exec sample -- sh -c 'cat /tmp/session.done' >"$tmp/done"
test "$(cat "$tmp/done")" = guest
test -f "$tmp/kernel-checked"
test ! -f "$tmp/live-returns"
bash "$tmp/watcher" machine stop sample --force --wait >"$tmp/answer"
test "$(cat "$tmp/answer")" = stop
test ! -f "$tmp/logs/one.log"
test -f "$tmp/kernel-checked"
grep -q 'job rewound job=1' "$tmp/live-returns"
echo 'The log survives stop'
