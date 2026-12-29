#!/bin/sh
# Every command must see the mark, even when the last one synced the file.
# A big job writes 40,000 pages, more than the 32,768 a mark keeps.
set -eu
test "$PWD" = /tmp
test ! -e mulligan-result
printf '%s\n' "$1" > mulligan-result
sync
case $1 in
    big-*)
        /pages 0 >/dev/null & one=$!
        /pages 0 >/dev/null & two=$!
        wait $one
        wait $two
        ;;
esac
test "$(cat mulligan-result)" = "$1"
printf 'done-%s\n' "$1"
