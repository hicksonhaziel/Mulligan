#!/bin/bash
# Installed as vx on PATH for the demo only. Preserve each exit code and
# both streams. Command arguments and diagnostics stay on the worker.
set -u
if [[ -z ${CAPTURE:-} ]]; then
    exec /usr/local/bin/vx "$@"
fi
umask 077
err=$(mktemp "$CAPTURE/cli.XXXXXXXX") || exit 1
result=0
/usr/local/bin/vx "$@" 2>"$err" || result=$?
cat "$err" >&2
if [[ $1 == --json ]]; then shift; fi
printf '%s %s %s\n' "$1" "$2" "$result" >>"$CAPTURE/steps"
exit "$result"
