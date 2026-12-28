#!/bin/bash
# Source before a run. A changed or truncated ring buffer fails closed.
host_start() {
    host_before=$(sudo -n dmesg --level=emerg,alert,crit,err,warn)
}
host_finish() {
    local now delta clock
    now=$(sudo -n dmesg --level=emerg,alert,crit,err,warn)
    clock=$(cat /sys/devices/system/clocksource/clocksource0/current_clocksource)
    echo "Clock source after=$clock"
    if [[ $now != "$host_before"* ]]; then
        printf 'Host ring changed\n%s\n' "$now"
        return 1
    fi
    delta=$(diff --new-line-format='%L' --old-line-format='' --unchanged-line-format='' \
        <(printf '%s\n' "$host_before") <(printf '%s\n' "$now") || test $? = 1)
    printf 'Host warning/error lines before=%s after=%s\n' \
        "$(grep -c . <<<"$host_before" || :)" "$(grep -c . <<<"$now" || :)"
    if [[ -n $delta ]]; then
        sed 's/^/HOST /' <<<"$delta"
        if grep -Ei 'kvm|virtax_host|BUG|WARNING' <<<"$delta" ||
            grep -Ev '^\[ *[0-9.]+\] (kauditd_printk_skb: [0-9]+ callbacks suppressed|hrtimer: interrupt took [0-9]+ ns|perf: interrupt took too long .*|workqueue: .* hogged CPU .*)$' <<<"$delta"; then
            return 1
        fi
    fi
    test "$clock" = tsc
}
