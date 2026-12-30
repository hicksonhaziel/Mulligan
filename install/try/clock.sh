#!/bin/bash
# KVM's own clock can be available but unstable. An ignored or partly
# skipped test is not a pass. Run as root on the disposable runner.
set -euo pipefail
clock=/sys/devices/system/clocksource/clocksource0
name=vm::arch::x86_64::state::tests::on_kvm_the_clocks_set_back_after_a_hold_leave_the_hold_out
log=$2
test "$(cat "$clock/current_clocksource")" = tsc
export VIRTAX_CHECK_SKIPPED=$log.lacking
touch "$VIRTAX_CHECK_SKIPPED"
"$1" --ignored --exact --nocapture --test-threads=1 "$name" 2>&1 | tee "$log"
test ! -s "$VIRTAX_CHECK_SKIPPED"
if grep -Fq LACKING "$log"; then exit 1; fi
grep -Fxq "test $name ... ok" "$log"
grep -Fq 'test result: ok. 1 passed; 0 failed; 0 ignored;' "$log"
