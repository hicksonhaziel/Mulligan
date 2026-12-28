#!/bin/bash
# Make a new regular file. The only guest executable is the static agent.
set -euo pipefail
test ! -e notebook.ext4
tree=$(mktemp -d)
mkdir "$tree"/{dev,proc,sys,tmp}
install -m 0755 mulligan-agent "$tree/init"
printf 'notebook-v1\n' > "$tree/.mulligan-lab"
mkfs.ext4 -q -F -L MULLIGAN_LAB -O '^orphan_file' -E lazy_itable_init=0,lazy_journal_init=0 -d "$tree" notebook.ext4 384M
e2fsck -fn notebook.ext4
sha256sum mulligan-host mulligan-agent notebook.ext4 vmlinuz
date -u
