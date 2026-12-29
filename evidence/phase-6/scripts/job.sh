#!/bin/sh
# Every command must see the mark, even when the last one synced the file.
set -eu
test "$PWD" = /tmp
test ! -e mulligan-result
printf '%s\n' "$1" > mulligan-result
sync
test "$(cat mulligan-result)" = "$1"
printf 'done-%s\n' "$1"
