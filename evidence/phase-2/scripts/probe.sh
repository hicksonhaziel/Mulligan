#!/bin/bash
set -euo pipefail
cd ~/phase2
uname -r
sha256sum virtax_vmm
for fault in clean tlb adjust; do
    echo "CASE $fault"
    rc=0
    sudo -n env VIRTAX_TRY_CASE="$fault" timeout 8 ./virtax_vmm \
        --ignored --nocapture restoring_a_live_processor || rc=$?
    echo "exit $rc"
    if [[ $fault == clean ]]; then
        test "$rc" = 0
    else
        test "$rc" = 101
    fi
done
