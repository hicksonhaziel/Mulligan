#!/bin/sh
# One job for the planted mistakes. Say what this guest sees, then make a
# mess in memory and on the disk that the next job must not find.
set -eu
test ! -e /root/left
printf 'job %s\n' "$1"
printf 'uptime %s\n' "$(cut -d' ' -f1 /proc/uptime)"
printf 'date %s\n' "$(date +%s)"
case $1 in
    disk*)
        # The root was made read-only before the mark. A live file system
        # writes on its own while the whole disk is read.
        printf 'disk %s\n' "$(dd if=/dev/vda bs=1M iflag=direct 2>/dev/null | sha256sum | cut -c1-64)"
        mount -o remount,rw /
        ;;
esac
echo "$1" >/root/left
dd if=/dev/urandom of=/root/mess bs=64k count=16 2>/dev/null
sync
