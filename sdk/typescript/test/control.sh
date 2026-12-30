#!/bin/sh
# A control tool on three pipes. Record each order before applying the fault.
set -eu
dir=${0%/*}
IFS= read -r fault <"$dir/fault"

fail() {
    printf '%s\n' "$1" >&2
    exit 1
}

case "$fault" in
    absent) fail "no VMM holds that machine" ;;
    hang-ready) exec sleep 8 ;;
esac
printf 'ready cpus=1 bytes=1 nets=0 boots=1\n'
marked=no
while IFS= read -r verb; do
    printf '%s\n' "$verb" >>"$dir/log"
    case "$fault" in
        "refuse-$verb") fail "$verb refused: Lost" ;;
        "hang-$verb") continue ;;
    esac
    if [ "$verb" = unmark ]; then marked=no; else marked=yes; fi
    if [ "$fault" = "wrong-$verb" ]; then verb=mark; fi
    printf '%s ok released=7\n' "$verb"
done

if [ "$marked" = yes ]; then fail "controller closed with a live mark"; fi
case "$fault" in
    stays) exec sleep 8 ;;
    late) fail "late failure" ;;
esac
