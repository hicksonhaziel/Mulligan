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
# KVM logs each processor register it lacks when a guest's kernel tries it.
# KNOWN_WARNINGS names a list of such lines, made on this host by the same
# guest on the unchanged virtax. Only those exact registers and values count
# as known. Any other line still ends the audit.
fresh() {
    awk -v list="${KNOWN_WARNINGS:-}" '
        BEGIN { if (list != "") while ((getline line <list) > 0) known[line] }
        {
            line = $0
            sub(/^\[[ 0-9.]+\] /, "", line)
            sub(/kvm \[[0-9]+\]: vcpu[0-9]+, guest rIP: 0x[0-9a-f]+ /, "", line)
            if (line ~ /^(kvm|kvm_amd|kvm_intel): Unhandled (RD|WR)MSR\(0x[0-9a-f]+\)( = 0x[0-9a-f]+)?$/ && line in known) next
            print
        }' "$1"
}
case "$1" in
  registers)
    # The list for KNOWN_WARNINGS, from the log lines on standard input.
    sed -E 's/^\[[ 0-9.]+\] //; s/kvm \[[0-9]+\]: vcpu[0-9]+, guest rIP: 0x[0-9a-f]+ //' |
        { grep -E '^(kvm|kvm_amd|kvm_intel): Unhandled (RD|WR)MSR\(0x[0-9a-f]+\)( = 0x[0-9a-f]+)?$' || true; } | sort -u
    exit
    ;;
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
    tail -c "+$(($(wc -c <boot-prefix)+1))" current >all-added
    tail -c "+$(($(wc -c <warning-prefix)+1))" warnings >all-warnings
    fresh all-added >added
    fresh all-warnings >added-warnings
    if [[ -n ${KNOWN_WARNINGS:-} ]]; then
        printf 'Same register warnings as the unchanged virtax %s\n' \
            "$(($(wc -l <all-warnings)-$(wc -l <added-warnings)))"
    fi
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
