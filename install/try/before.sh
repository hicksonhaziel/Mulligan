#!/bin/bash
# Boot the demo's guest on the released virtax, before Mulligan's build
# goes in. A guest kernel tries some processor registers that KVM lacks,
# and KVM logs each one. It also logs some that virtax itself writes back
# when it restores a processor. Hibernating and waking the machine does
# that on the release. Save the list for the audit, which then accepts
# those exact registers and values and nothing else. Do the same for the
# warnings in the guest's own kernel log.
# Only dmesg needs root. The files belong to the user who runs this.
# shellcheck disable=SC2024
set -euo pipefail
umask 077
work=$1
record=$2
sha256sum --check --quiet "$work/original"
test ! -e /run/virtax/rewind
name=before-$RANDOM$RANDOM
ident() { python3 -c 'import json,sys;print(json.load(sys.stdin)["id"])'; }
# vx names the machine as it waits. Keep that in the private directory.
exec 3>&2 2>"$work/before-errors"
trap 'echo "The control boot on the released virtax stopped at line $LINENO" >&3' ERR
sudo -n dmesg >"$work/dmesg-before"
disk=$(vx --json disk from-image docker.io/library/python:3.12-slim --name "$name" | ident)
vx disk wait "$disk" >/dev/null
machine=$(vx --json machine create "$disk" --cpus 1 --memory 1G --name "$name" -- sleep 3600 | ident)
vx machine wait "$machine" running >/dev/null
# The demo boots its machine twice, so do that here too.
vx machine exec "$machine" -- true
vx machine stop "$machine" --wait >/dev/null
vx machine start "$machine" --wait >/dev/null
vx machine exec "$machine" -- dmesg >"$work/guest-kernel"
vx machine hibernate "$machine" --wait >/dev/null
vx machine wake "$machine" --wait >/dev/null
vx machine exec "$machine" -- true
vx machine stop "$machine" --force --wait >/dev/null
vx --json machine remove "$machine" >/dev/null
vx --json disk remove "$disk" >/dev/null
sudo -n dmesg >"$work/dmesg-after"
size=$(wc -c <"$work/dmesg-before")
cmp -n "$size" "$work/dmesg-before" "$work/dmesg-after"
tail -c "+$((size + 1))" "$work/dmesg-after" |
    bash evidence/phase-6/scripts/audit.sh registers >"$work/known-registers"
echo "Registers KVM lacks, tried by the guest or restored by the released virtax: $(wc -l <"$work/known-registers")"
tee "$record/registers.txt" <"$work/known-registers"
test -s "$work/guest-kernel"
# The same pattern as in evidence/causes/scripts/watch.sh.
sed -nE 's/^\[[ 0-9.]+\] //; /WARNING:|BUG:|detected stalls|kernel panic|soft lockup/Ip' \
    "$work/guest-kernel" >"$work/known-guest"
echo "Warnings of the guest's kernel on the released virtax: $(wc -l <"$work/known-guest")"
tee "$record/guest-warnings.txt" <"$work/known-guest"
