#!/bin/bash
# Build a new regular file as the lab user. No host volumes are mounted here.
set -euo pipefail
cd ~/phase3
test "$(id -u)" = 1000
test ! -e template.ext4
mkdir -p packages
if ! compgen -G 'packages/postgresql-16_*.deb' >/dev/null; then
    (cd packages && apt download postgresql-16 postgresql-client-16 libpq5)
fi
tree=$(mktemp -d "$PWD/root.XXXXXXXX")
for package in packages/*.deb; do
    dpkg-deb -x "$package" "$tree"
    dpkg-deb -f "$package" Package Version
done
cc -std=c11 -Wall -Wextra -Werror -O2 -static init.c -o "$tree/init"
sha256sum init.c
(cd "$tree" && sha256sum init)
cd "$tree"
mkdir -p dev proc sys tmp etc sbin bin lib64 lib/x86_64-linux-gnu
chmod 1777 tmp
printf 'root:x:0:0:root:/:/bin/sh\nlab:x:1000:1000:lab:/db:/bin/sh\n' >etc/passwd
printf 'root:x:0:\nlab:x:1000:\n' >etc/group
printf 'hosts: files\npasswd: files\ngroup: files\n' >etc/nsswitch.conf
cp /etc/mke2fs.conf etc/
cp -a /usr/share/zoneinfo usr/share/
cp /usr/bin/busybox bin/sh
cp /usr/bin/rm bin/rm
cp /usr/sbin/mkfs.ext4 sbin/mkfs.ext4
cp -L /lib64/ld-linux-x86-64.so.2 lib64/
export LD_LIBRARY_PATH="$PWD/usr/lib/x86_64-linux-gnu"
pg=usr/lib/postgresql/16
for program in "$pg"/bin/{postgres,psql,pg_amcheck} "$pg"/lib/{amcheck,plpgsql}.so bin/rm sbin/mkfs.ext4; do
    ldd "$program" | awk '/=> \// {print $3}'
done | sort -u | while read -r lib; do
    case "$lib" in "$tree"/*) continue;; esac
    cp -L "$lib" lib/x86_64-linux-gnu/
done
"$pg"/bin/initdb -D db --username=lab -A trust --locale=C --encoding=UTF8 --no-sync > ../initdb.log
cat >>db/postgresql.conf <<'CONF'
listen_addresses = ''
unix_socket_directories = '/tmp'
shared_buffers = '16MB'
max_connections = 12
autovacuum = off
jit = off
fsync = on
synchronous_commit = on
log_checkpoints = off
timezone = 'UTC'
log_timezone = 'UTC'
CONF
printf 'disposable-v1\n' >.mulligan-lab
unset LD_LIBRARY_PATH
du -sh .
mkfs.ext4 -q -F -L MULLIGAN_LAB -O '^orphan_file' -E lazy_itable_init=0,lazy_journal_init=0 -d . ../template.ext4 384M
cd ..
e2fsck -fn template.ext4
sha256sum template.ext4 ../phase1/vmlinuz
date -u
