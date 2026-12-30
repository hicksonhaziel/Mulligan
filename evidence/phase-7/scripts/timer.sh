#!/bin/bash
# What Linux knows about lost time on the lab server. It prints "hrtimer:
# interrupt took" only once per boot, so read the counters behind it.
set -euo pipefail
awk '/nr_hangs/ {n+=$3} /max_hang_time/ {if ($3+0>m) m=$3+0} END {printf "hangs %d longest_ns %d\n", n, m}' /proc/timer_list
awk '/^cpu / {printf "steal_ticks %d\n", $9}' /proc/stat
cut -d' ' -f1 /proc/uptime | sed 's/^/uptime /'
cat /sys/devices/system/clocksource/clocksource0/current_clocksource
sha256sum /usr/local/bin/virtax-vmm | cut -c1-12
dmesg | grep -F 'hrtimer' || echo "no hrtimer line"
