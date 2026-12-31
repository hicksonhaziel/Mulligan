#!/bin/bash
# KVM's own clock can be available but unstable, and Intel's and AMD's KVM
# read a processor back differently. An ignored or partly skipped test is
# not a pass. Run as root on the disposable runner.
set -euo pipefail
clock=/sys/devices/system/clocksource/clocksource0
log=$2
test "$(cat "$clock/current_clocksource")" = tsc
export VIRTAX_CHECK_SKIPPED=$log.lacking
touch "$VIRTAX_CHECK_SKIPPED"
: >"$log"
for name in \
    vm::arch::x86_64::state::tests::on_kvm_the_clocks_set_back_after_a_hold_leave_the_hold_out \
    vm::rewind::prove::tests::a_processor_with_null_segments_reads_back_as_marked; do
    "$1" --ignored --exact --nocapture --test-threads=1 "$name" 2>&1 | tee "$log.one"
    # The guest's own line can come between the name and its verdict.
    grep -Fq "test $name ... " "$log.one"
    grep -Fq 'test result: ok. 1 passed; 0 failed; 0 ignored;' "$log.one"
    cat "$log.one" >>"$log"
done
test ! -s "$VIRTAX_CHECK_SKIPPED"
if grep -Fq LACKING "$log"; then exit 1; fi
