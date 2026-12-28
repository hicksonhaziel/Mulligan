#!/bin/bash
set -euo pipefail
case "${1-}:${2-}" in
    memory:the_counter|release:release_walks) ;;
    gate:the_same|smoke:the_same|page:the_same|release-error:the_same|still:the_same|\
    offset:the_same|register:the_same|wall:the_same|tlb:the_same) ;;
    *) echo "Select memory the_counter, release release_walks, or a rewind case with the_same" >&2; exit 2 ;;
esac
cd ~/phase1
test "$(./rewind_lab --ignored --list "$2" | grep -c ': test$')" = 1
test "$(uname -r)" = 7.0.0-56-generic
test "$(cat /sys/devices/system/clocksource/clocksource0/current_clocksource)" = tsc
test -e /sys/module/virtax_host
test ! -e /sys/module/virtax_host/parameters/fail_writebacks
test -z "$(pgrep -x rewind_lab || true)"
uname -r
sha256sum rewind_lab vmlinuz root.ext4
echo "mode=$1"
date -u
before=$(sudo -n dmesg --level=emerg,alert,crit,err,warn |wc -l)
rc=0
sudo -n env VIRTAX_TRY_ROOT="$PWD/root.ext4" VIRTAX_TRY_KERNEL="$PWD/vmlinuz" VIRTAX_TRY_CASE="$1" timeout 2700 ./rewind_lab --ignored --nocapture --test-threads=1 "$2" || rc=$?
echo "test_exit=$rc"
echo "Host warnings and errors during test"
sudo -n dmesg --level=emerg,alert,crit,err,warn |tail -n +"$((before+1))"
after=$(sudo -n dmesg --level=emerg,alert,crit,err,warn|wc -l)
echo "Host warning/error lines before=$before after=$after"
date -u
test "$after" = "$before" && exit "$rc"
exit 1
