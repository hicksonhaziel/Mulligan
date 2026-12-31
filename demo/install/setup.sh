#!/bin/bash
# Put the page on a server that already runs virtax with our rewind build.
#
#   sudo bash setup.sh DISK MACHINES LOOKOUT
#
# DISK is a ready disk made from docker.io/library/python:3.12-alpine, LOOKOUT
# the program built from demo/lookout. The control API's address and key are read from /etc/mulligan-demo.env.
set -euo pipefail
[[ $EUID == 0 && $# == 3 ]] || { echo "usage: sudo bash setup.sh DISK MACHINES LOOKOUT" >&2; exit 1; }
here=$(cd "$(dirname "$0")" && pwd)
to=/opt/mulligan-demo
id mulligan-demo &>/dev/null || useradd --system --no-create-home --shell /usr/sbin/nologin mulligan-demo
install -m755 "$here/mulligan-demo-root" /usr/local/sbin/
install -m755 "$here/mulligan-demo-control" /usr/local/bin/
echo 'mulligan-demo ALL=(root) NOPASSWD: /usr/local/sbin/mulligan-demo-root' >/etc/sudoers.d/mulligan-demo
chmod 440 /etc/sudoers.d/mulligan-demo
visudo -cq
install -d "$to/demo"
[[ -x $to/venv/bin/python ]] || python3 -m venv "$to/venv"
# The server has no way out to the internet once it is public.
"$to/venv/bin/python" -c "import aiohttp, mulligan, virtax" 2>/dev/null ||
    "$to/venv/bin/pip" install -q aiohttp==3.14.5 virtax==0.1.25 "$here/../../pytest-mulligan"
for part in page server shop; do
    rm -rf "${to:?}/demo/$part"
    cp -r "$here/../$part" "$to/demo/"
done
install -m755 "$3" "$to/lookout"
# aiohttp sends the packed copy beside a file to every browser that takes it.
find "$to/demo/page" -type f -size +2k -exec gzip -9 -k {} +
chmod -R u=rwX,go=rX "$to"
# worker.sh keeps its settings in /run. This page has to survive a reboot.
for unit in virtax-worker virtax-storage; do
    install -d "/etc/systemd/system/$unit.service.d"
    printf '[Service]\nEnvironment=VIRTAX_REWIND_DIR=/run/virtax/rewind\n' \
        >"/etc/systemd/system/$unit.service.d/rewind.conf"
done
printf '%s\n' 'd /run/virtax/rewind 0700 root root' \
    'w /sys/devices/system/clocksource/clocksource0/current_clocksource - - - - tsc' \
    >/etc/tmpfiles.d/mulligan-demo.conf
env=/etc/mulligan-demo.env
sed -i '/^DEMO_/d' "$env"
printf 'DEMO_DISK=%s\nDEMO_MACHINES=%s\n' "$1" "$2" >>"$env"
chmod 600 "$env"
install -m644 "$here/mulligan-demo.service" /etc/systemd/system/
systemctl daemon-reload
systemctl enable -q mulligan-demo
systemctl restart mulligan-demo
