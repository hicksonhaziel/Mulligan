#!/bin/bash
set -euo pipefail
cd ~/phase2
tree=$(mktemp -d)
mkdir "$tree"/{tmp,dev,proc,sys}
cc -std=c11 -static -Wall -Wextra -Werror -O2 load.c -o "$tree/init"
cp /usr/bin/busybox "$tree/busybox"
python3 -c 'import sys; sys.stdout.buffer.write(b"Z" * (2 << 20))' >"$tree/pattern"
test ! -f load.ext4
mkfs.ext4 -q -F -d "$tree" load.ext4 32M
sha256sum load.c "$tree/init" "$tree/busybox" load.ext4 ../phase1/vmlinuz
