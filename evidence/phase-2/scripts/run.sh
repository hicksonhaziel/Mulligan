#!/bin/bash
set -euo pipefail
cd ~/phase2
test "$(uname -r)" = 7.0.0-56-generic
test "$(cat /sys/devices/system/clocksource/clocksource0/current_clocksource)" = tsc
test -e /sys/module/virtax_host
test ! -e /sys/module/virtax_host/parameters/fail_writebacks
test -z "$(pgrep -x rewind_lab || true)"
case "$1" in
    half|msr|xsave|offset|nohash|smoke|wall) root=../phase1/root.ext4 ;;
    *) root=load.ext4 ;;
esac
uname -r
sha256sum rewind_lab ../phase1/vmlinuz "$root"
echo "CASE $1"
date -u
before=$(sudo -n dmesg --level=emerg,alert,crit,err,warn |wc -l)
rc=0
sudo -n env VIRTAX_TRY_ROOT="$PWD/$root" VIRTAX_TRY_KERNEL="$PWD/../phase1/vmlinuz" VIRTAX_TRY_CASE="$1" timeout 3600 ./rewind_lab --ignored --nocapture --test-threads=1 --exact the_same_process_returns_to_its_mark || rc=$?
echo "test_exit=$rc"
sudo -n dmesg --level=emerg,alert,crit,err,warn |tail -n +"$((before+1))"
after=$(sudo -n dmesg --level=emerg,alert,crit,err,warn|wc -l)
echo "Host warning/error lines before=$before after=$after"
date -u
test "$after" = "$before" || exit 1
exit "$rc"
