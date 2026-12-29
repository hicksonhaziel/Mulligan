#!/bin/bash
# Put the rewind build of virtax on one disposable server, or take it off.
#
#   sudo bash worker.sh DIR     DIR holds virtax-vmm, virtax-worker and rewind
#   sudo bash worker.sh --undo  bring the original binaries back
#
# Needs an installed virtax 0.1.25 with no machine running. The settings
# live in /run and go away with a reboot. Run it again after one.
set -euo pipefail
bin=/usr/local/bin
setting=/run/virtax/rewind
units=(virtax-worker virtax-storage)
fail() { echo "$1" >&2; exit 1; }

[[ $EUID == 0 ]] || fail "run as root"
[[ $# == 1 ]] || fail "usage: worker.sh DIR | --undo"
[[ $(uname -m) == x86_64 ]] || fail "x86-64 only"
for unit in "${units[@]}"; do
    systemctl cat "$unit" >/dev/null 2>&1 || fail "no $unit here, install virtax first"
done

stop() {
    # The worker keeps a few idle VMMs. A running machine holds memory.
    "$1" inventory 0 0 >/dev/null || fail "stop every machine on this server first"
    systemctl stop "${units[@]}"
    pkill -TERM -x virtax-vmm || true
    for _ in {1..50}; do
        pgrep -x virtax-vmm >/dev/null || return 0
        sleep 0.1
    done
    fail "a virtax-vmm process does not end"
}

start() {
    systemctl daemon-reload
    systemctl start virtax-storage
    systemctl start virtax-worker
    sleep 4
    systemctl is-active "${units[@]}"
}

if [[ $1 == --undo ]]; then
    for name in virtax-vmm virtax-worker; do
        [[ -e $bin/$name.before-rewind ]] || fail "nothing to undo"
    done
    stop "$bin/virtax-rewind"
    for name in virtax-vmm virtax-worker; do
        mv "$bin/$name.before-rewind" "$bin/$name"
    done
    for unit in "${units[@]}"; do
        rm -f "/run/systemd/system/$unit.service.d/rewind.conf"
    done
    rm -f "$bin/virtax-rewind"
    start
    echo "the original build is back"
    exit 0
fi

for name in virtax-vmm virtax-worker rewind; do
    [[ -x $1/$name ]] || fail "no $name in $1"
done
clock=/sys/devices/system/clocksource/clocksource0
grep -qw tsc "$clock/available_clocksource" || fail "this server has no stable TSC clock"
stop "$1/rewind"
echo tsc >"$clock/current_clocksource"
install -d -m700 "$setting"
for unit in "${units[@]}"; do
    install -d "/run/systemd/system/$unit.service.d"
    printf '[Service]\nEnvironment=VIRTAX_REWIND_DIR=%s\n' "$setting" \
        >"/run/systemd/system/$unit.service.d/rewind.conf"
done
for name in virtax-vmm virtax-worker; do
    [[ -e $bin/$name.before-rewind ]] || cp -p "$bin/$name" "$bin/$name.before-rewind"
    install -m755 "$1/$name" "$bin/$name"
done
install -m755 "$1/rewind" "$bin/virtax-rewind"
start
echo "ready, settings in $setting"
