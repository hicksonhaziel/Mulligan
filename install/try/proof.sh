#!/bin/bash
# Record only public receipts. Inventory identifiers and kernel logs stay
# in a private directory on the ephemeral runner.
set -euo pipefail
work=$1
agent=$2
python=$3
record=$4
tools=evidence/causes/scripts
for case in shop control; do
    bash install/try/space.sh "$work" | tee -a "$record/space.txt"
    echo "Running $case"
    bash "$tools/run.sh" "$case" "$work/$case" "$agent" "$python"
    mkdir "$record/$case"
    cp "$work/$case"/{audit.log,result.jsonl,returns.raw} "$record/$case/"
    python3 "$tools/check.py" "$record/$case"
done
python3 install/try/summary.py "$record" | tee -a "$GITHUB_STEP_SUMMARY"
