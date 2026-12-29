#!/bin/bash
# Save the full boot prefix locally before the first test. Publish only
# counts and the new diagnostics after checking for host identifiers.
set -euo pipefail
cd "$(dirname "$0")"
test "$(cat /sys/devices/system/clocksource/clocksource0/current_clocksource)" = tsc
for unit in apt-daily.timer apt-daily-upgrade.timer apt-daily.service apt-daily-upgrade.service; do
    state=$(systemctl show "$unit" -p ActiveState --value)
    if [[ $state != inactive ]]; then
        echo "Expected inactive $unit, found $state" >&2
        exit 1
    fi
done
starts() {
    local unit time
    for unit in virtax-storage.service virtax-worker.service; do
        systemctl is-active --quiet "$unit" || return 1
        time=$(systemctl show "$unit" -p ExecMainStartTimestampMonotonic --value) || return 1
        [[ $time =~ ^[1-9][0-9]*$ ]] || return 1
        printf '%s %s\n' "$unit" "$time"
    done
}
case "$1" in
  begin)
    test ! -e boot-prefix
    test ! -e service-starts
    starts >service-starts
    sudo -n dmesg >boot-prefix
    sudo -n dmesg --level=emerg,alert,crit,err,warn >warning-prefix
    ;;
  check)
    starts >service-current
    diff -u service-starts service-current
    echo "Apt inactive, storage and worker start times unchanged"
    sudo -n dmesg >current
    sudo -n dmesg --level=emerg,alert,crit,err,warn >warnings
    cmp -n "$(wc -c <boot-prefix)" boot-prefix current
    cmp -n "$(wc -c <warning-prefix)" warning-prefix warnings
    tail -c "+$(($(wc -c <boot-prefix)+1))" current >added
    tail -c "+$(($(wc -c <warning-prefix)+1))" warnings >added-warnings
    printf 'New host warnings %s\n' "$(wc -l <added-warnings)"
    if grep -Eqi 'kvm|virtax_host|BUG|WARNING' added; then
        echo 'Stop and inspect the host log'
        exit 1
    fi
    test ! -s added-warnings
    ;;
  *) exit 2 ;;
esac
date -u
sudo -n ./rewind inventory
