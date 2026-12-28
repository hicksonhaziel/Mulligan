#!/usr/bin/env bash
# Run on crash. The installer keeps its state on this machine.
set -euo pipefail
umask 077
case "$1" in
    live|settled) runner=phase0 ;;
    forced) runner=phase0-forced ;;
    *) exit 2 ;;
esac
single="$HOME/lab/single"
addr=$(awk -F'"' '/^at =/{print $2; exit}' "$single/cluster.toml")
test -n "$addr"
test -s "$single/.virtax-state/api-key"
socket="$single/measure-$$.sock"
ssh -fNM -o ExitOnForwardFailure=yes -o BatchMode=yes -S "$socket" -L "127.0.0.1:7400:$addr:7400" phase0-lab
trap 'ssh -S "$socket" -O exit phase0-lab >/dev/null 2>&1 || true' EXIT
cd ~/virtax/sdk/typescript
export VIRTAX_API=127.0.0.1
VIRTAX_API_KEY=$(cat "$single/.virtax-state/api-key")
export VIRTAX_API_KEY
timeout 900 bun run "try/$runner.ts" "$1" 2>"$single/$1-$$.err"
