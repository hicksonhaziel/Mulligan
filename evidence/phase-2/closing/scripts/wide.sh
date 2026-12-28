#!/bin/bash
set -euo pipefail
cd ~/phase2
patch -o framed.c load.c < load.patch
tree=$(mktemp -d)
mkdir "$tree"/{tmp,dev,proc,sys}
cc -std=c11 -static -Wall -Wextra -Werror -O2 framed.c -o "$tree/init"
cp /usr/bin/busybox "$tree/busybox"
python3 -c 'import sys; sys.stdout.buffer.write(b"Z" * (2 << 20))' >"$tree/pattern"
test ! -f framed.ext4
mkfs.ext4 -q -F -d "$tree" framed.ext4 32M
sha256sum load.c load.patch framed.c "$tree/init" "$tree/busybox" framed.ext4 ../phase1/vmlinuz
