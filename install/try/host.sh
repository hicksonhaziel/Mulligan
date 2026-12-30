#!/bin/bash
# The exact worker prerequisites that vary between hosted images.
set -euo pipefail
clock=/sys/devices/system/clocksource/clocksource0
uname -mr
printf 'Processors %s\n' "$(nproc)"
grep -m1 '^model name' /proc/cpuinfo
grep '^MemTotal:' /proc/meminfo
for path in / /mnt /tmp; do
    printf 'Storage for %s (MiB)\n' "$path"
    df -Bm --output=size,avail "$path"
done
printf 'Current clock %s\n' "$(cat "$clock/current_clocksource")"
printf 'Available clocks %s\n' "$(cat "$clock/available_clocksource")"
test -c /dev/kvm
test "$(cat "$clock/current_clocksource")" = tsc
config=/boot/config-$(uname -r)
if [[ ! -f $config ]]; then
    config=/lib/modules/$(uname -r)/build/include/config/auto.conf
fi
grep -Ex 'CONFIG_(MAPPING_DIRTY_HELPERS|KVM|VHOST_NET|VETH|VXLAN|WIREGUARD|TUN|BRIDGE)=[my]' "$config"
grep -Fxq 'CONFIG_MAPPING_DIRTY_HELPERS=y' "$config"
