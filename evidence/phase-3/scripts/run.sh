#!/bin/bash
set -euo pipefail
cd ~/phase3
case "$1" in disk-smoke|disk|disk-unfrozen|disk-all|disk-hot) ;; *) exit 2;; esac
test "$(uname -r)" = 7.0.0-56-generic
test -f template.ext4 && test ! -L template.ext4
test -e /sys/module/virtax_host
test ! -e /sys/module/virtax_host/parameters/fail_writebacks
test -z "$(pgrep -x rewind_lab || true)"
test "$(cat /sys/devices/system/clocksource/clocksource0/current_clocksource)" = tsc
source ../phase2/host.sh
host_start
trap 'host_finish || exit 1' EXIT
tmp=$(mktemp -d "volume.XXXXXXXX")
backing="$tmp/root.ext4"
date -u
uname -r
sha256sum ../phase2/rewind_lab ../phase1/vmlinuz template.ext4
echo "CASE $1"
sudo -n env VIRTAX_TRY_ROOT="$PWD/template.ext4" VIRTAX_TRY_BACKING="$PWD/$backing" \
    VIRTAX_TRY_KERNEL="$PWD/../phase1/vmlinuz" VIRTAX_TRY_CASE="$1" \
    timeout 7200 ../phase2/rewind_lab --ignored --nocapture --test-threads=1 --exact the_same_process_returns_to_its_mark
test -f "$backing" && test ! -L "$backing"
original=$(sudo -n sha256sum "$backing")
echo "$original"
mode=frozen
check="$backing"
if [[ $1 == disk-unfrozen ]]; then
    check="$tmp/replay.ext4"
    sudo -n cp --reflink=auto "$backing" "$check"
    echo "journal_only $check"
    mode=unfrozen
fi
sudo -n python3 -I ./root_check.py "$mode" "$check"
sudo -n sha256sum -c - <<<"$original"
date -u
