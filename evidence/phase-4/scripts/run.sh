#!/bin/bash
# Run sequentially inside the isolated Ubuntu lab, after the TSC preflight.
set -euo pipefail
cd ~/phase4
test "$(uname -r)" = 7.0.0-56-generic
test -e /sys/module/virtax_host
test ! -e /sys/module/virtax_host/parameters/fail_writebacks
test -z "$(pgrep -x rewind_lab || true)"
test "$(cat /sys/devices/system/clocksource/clocksource0/current_clocksource)" = tsc
source ../phase2/host.sh
host_start
trap 'host_finish || exit 1' EXIT
case "$1" in
    ordinary)
        image=../phase3/template.ext4
        cmd=(./rewind_lab --ignored --nocapture --test-threads=1 --exact the_same_process_returns_to_its_mark)
        ;;
    notebook)
        image=notebook.ext4
        cmd=(./mulligan-host lab ./rewind_lab)
        ;;
    *) exit 2 ;;
esac
test -f "$image" && test ! -L "$image"
tmp=$(mktemp -d "volume.XXXXXXXX")
backing="$tmp/root.ext4"
date -u
uname -r
sha256sum rewind_lab mulligan-host ../phase1/vmlinuz "$image"
echo "CASE $1"
sudo -n env VIRTAX_TRY_ROOT="$PWD/$image" VIRTAX_TRY_BACKING="$PWD/$backing" \
    VIRTAX_TRY_KERNEL="$PWD/../phase1/vmlinuz" VIRTAX_TRY_CASE="$1" \
    MULLIGAN_ROUNDS="${2:-1000}" timeout 3600 "${cmd[@]}"
test -f "$backing" && test ! -L "$backing"
sudo -n sha256sum "$backing"
date -u
