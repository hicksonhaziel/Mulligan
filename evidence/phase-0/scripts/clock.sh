#!/usr/bin/env bash
# Run only in the disposable inner lab, separately from baseline timings.
set -euo pipefail
test "$(uname -r)" = 7.0.0-56-generic
cd ~/phase0
test ! -e /sys/module/virtax_host
dev=/sys/devices/system/clocksource/clocksource0
choice=$dev/current_clocksource
before=$(cat "$choice")
test "$before" = kvm-clock
grep -qw tsc "$dev/available_clocksource"
restore() {
    echo "$before" | sudo -n tee "$choice" >/dev/null
    echo "restored $(cat "$choice")"
    test "$(cat "$choice")" = "$before"
}
trap restore EXIT
echo "before $before"
echo tsc | sudo -n tee "$choice" >/dev/null
echo "during $(cat "$choice")"
test "$(cat "$choice")" = tsc
sha256sum kvm-tests
sudo -n timeout 120 ./kvm-tests --ignored --nocapture --exact vm::arch::x86_64::state::tests::on_kvm_the_clocks_set_back_after_a_hold_leave_the_hold_out
test "$(cat "$choice")" = tsc
