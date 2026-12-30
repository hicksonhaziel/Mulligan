#!/usr/bin/env bash
# Runs the remap test of remap_test.patch and prints one table: how often a
# guest read through an old address translation after a rewind.
#
#   run.sh TEST_PROGRAM [LOG]
#
# TEST_PROGRAM is what `cargo test -p virtax-vmm --features rewind --lib
# --no-run` built from the patched tree. It needs /dev/kvm and no root.
set -euo pipefail

test=$(realpath "$1")
log=${2:-remap.log}
out=${GITHUB_STEP_SUMMARY:-/dev/stdout}

{
    grep -m1 '^model name' /proc/cpuinfo
    uname -r
    "$test" --ignored --nocapture --test-threads=1 \
        a_rewound_processor_forgets_the_translations_it_learnt_since
} 2>&1 | tee "$log"

# A renamed test would pass here without running.
grep -q '^test result: ok. 1 passed' "$log"

wrong() {
    sed -n "s/.*$1 tables_back=$2 rounds=1000 wrong=\([0-9]*\) .*/\1/p" "$log" |
        paste -sd+ | bc
}

{
    echo "| $(sed -n '1s/.*: //p' "$log"), Linux $(sed -n 2p "$log") | Wrong rounds |"
    echo "|---|---:|"
    echo "| As shipped, with our flush | $(wrong None true) of 2,000 |"
    echo "| The same without our flush | $(wrong Translations true) of 1,000 |"
    echo "| Control: the page tables are not put back | $(wrong None false) of 1,000 |"
    echo
    if grep -q 'cannot show the missing flush' "$log"; then
        echo "This machine flushes by itself, so it says nothing about our flush."
    fi
} >>"$out"
