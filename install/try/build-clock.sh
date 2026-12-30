#!/bin/bash
# From the root of the pinned virtax checkout, after ./setup.
set -euo pipefail
cargo test --locked -p virtax-vmm --features rewind --lib --no-run \
    --message-format=json-render-diagnostics |
    python3 -c '
import json, shutil, sys
rows = [json.loads(line) for line in sys.stdin]
[test] = [r["executable"] for r in rows
          if r["reason"] == "compiler-artifact"
          and r["target"]["name"] == "virtax_vmm" and r["profile"]["test"]
          and r["executable"]]
shutil.copy2(test, sys.argv[1])
' "$1"
