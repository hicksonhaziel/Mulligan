#!/bin/bash
# Try root_check.py on good copies and on copies that were damaged on purpose.
#
#     test-check-root.sh DIR      DIR holds the copies that control.py made
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
from=$1
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
bad=0

try() { # WANT MODE COPY [DEBUGFS COMMAND]
    local rc=0 got=pass
    cp "$from/$3.ext4" "$work/root.ext4"
    if [[ -n ${4-} ]]; then
        debugfs -w -R "$4" "$work/root.ext4" >/dev/null 2>&1
        ! cmp -s "$from/$3.ext4" "$work/root.ext4" || { echo "no damage done: $4"; exit 1; }
    fi
    python3 -I "$here/root_check.py" "$2" "$work/root.ext4" >"$work/log" 2>&1 || rc=$?
    test "$rc" = 0 || got=fail
    echo "want=$1 got=$got mode=$2 copy=$3 damage='${4-none}'"
    test "$got" = "$1" || bad=1
}

try pass frozen frozen
try pass unfrozen live-now
try pass unfrozen live-later
try pass unfrozen live-insert
try fail frozen live-now
try fail unfrozen live-now "freeb 2000 1"
try fail unfrozen live-now "setb 90000 1"
try fail unfrozen live-now "set_bg 0 free_blocks_count 5"
try fail unfrozen live-now "clri /db/PG_VERSION"
try fail unfrozen live-now "unlink /db/PG_VERSION"
try fail unfrozen live-now "set_inode_field /db/PG_VERSION links_count 3"
try fail frozen frozen "freei /db/PG_VERSION"
try fail frozen frozen "set_super_value free_blocks_count 5"
test "$bad" = 0 && echo "13 of 13 as expected"
