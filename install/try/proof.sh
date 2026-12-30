#!/bin/bash
# Record only public receipts. Inventory identifiers and kernel logs stay
# in a private directory on the ephemeral runner.
set -euo pipefail
work=$1
agent=$2
python=$3
record=$4
tools=evidence/causes/scripts
mkdir "$work/report"
install -m 755 install/try/trace.sh "$work/report/vx"
# Establish the clean order on a new machine before trying the sale.
for case in control shop; do
    bash install/try/space.sh "$work" | tee -a "$record/space.txt"
    echo "Running $case"
    if PATH="$work/report:$PATH" bash "$tools/run.sh" "$case" "$work/$case" "$agent" "$python"; then
        echo "Audited $case"
    else
        code=$?
        echo "The $case audit stopped with status $code"
        umask 077
        sudo -n journalctl -u virtax-worker -u virtax-storage -n 100 --no-pager |
            tee "$work/$case/services" >/dev/null || true
        sudo -n python3 -I install/try/diagnose.py "$work/$case"
        exit "$code"
    fi
    mkdir "$record/$case"
    cp "$work/$case"/{audit.log,result.jsonl,returns.raw} "$record/$case/"
    python3 "$tools/check.py" "$record/$case"
done
python3 install/try/summary.py "$record" | tee -a "$GITHUB_STEP_SUMMARY"
