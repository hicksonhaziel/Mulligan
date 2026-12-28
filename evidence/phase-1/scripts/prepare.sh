#!/bin/bash
# Run on the inner Ubuntu VM after checkpointing. Keep TSC selected through the lab.
set -euo pipefail
test "$(uname -r)" = 7.0.0-56-generic
if systemctl is-active --quiet virtax-worker; then
    echo "Stop the worker before preparing the isolated lab" >&2
    exit 1
fi
test ! -e /sys/module/virtax_host
cd ~/phase0
uname -r
file ../phase1/vmlinuz
sha256sum ../phase1/vmlinuz kvm-tests stock/virtax_host.ko
dev=/sys/devices/system/clocksource/clocksource0/current_clocksource
echo tsc | sudo -n tee "$dev"
test "$(cat "$dev")" = tsc
result=$(sudo -n timeout 120 ./kvm-tests --ignored --nocapture --exact vm::arch::x86_64::state::tests::on_kvm_the_clocks_set_back_after_a_hold_leave_the_hold_out 2>&1) || { echo "$result"; exit 1; }
echo "$result"
grep -q '1 passed' <<< "$result"
if grep -q LACKING <<< "$result"; then exit 1; fi
sudo -n insmod stock/virtax_host.ko
grep '^virtax_host ' /proc/modules | cut -d' ' -f1-5
test ! -e /sys/module/virtax_host/parameters/fail_writebacks
date -u
