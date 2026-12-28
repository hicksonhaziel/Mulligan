#!/bin/bash
# Build an isolated, unmounted ext4 image with no shell or background services.
set -euo pipefail
cd ~/phase1
tree=$(mktemp -d)
mkdir "$tree"/{tmp,dev,proc,sys}
cc -std=c11 -static -Wall -Wextra -Werror -O2 counter.c -o "$tree/init"
mkfs.ext4 -q -F -d "$tree" root.ext4 32M
sha256sum counter.c "$tree/init" root.ext4 vmlinuz
