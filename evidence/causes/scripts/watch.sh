#!/bin/bash
# On this otherwise idle worker the guest can answer after pytest teardown,
# or after an explicit collection failure. A lost controller can leave it
# parked. Never wait for a guest command in the path that stops it.
set -u
umask 077
if [[ $1 == machine && $2 == exec && ${4:-} == -- ]] &&
    { [[ ${5:-} == sh && ${6:-} == -c && ${7:-} == *'/tmp/session.done'* ]] ||
      [[ ${5:-} == cat && ${6:-} == /tmp/collection-failed ]]; }; then
    "$REAL_VX" "$@" || exit $?
    # The audit still requires kernel-checked, even if everything else
    # succeeds. Keep this command's own status and output for the caller.
    (
        set -e
        test ! -e "$CAPTURE/kernel"
        timeout -k 2 10 "$REAL_VX" machine exec "$3" -- uname -r >"$CAPTURE/release"
        timeout -k 2 15 "$REAL_VX" machine exec "$3" -- dmesg >"$CAPTURE/kernel"
        test -s "$CAPTURE/kernel"
        # KNOWN_GUEST lists the warnings that the same guest prints on this
        # host with the unchanged virtax. Only those exact lines may appear.
        sed -nE 's/^\[[ 0-9.]+\] //; /WARNING:|BUG:|detected stalls|kernel panic|soft lockup/Ip' \
            "$CAPTURE/kernel" >"$CAPTURE/warned"
        status=0
        grep -vxFf "${KNOWN_GUEST:-/dev/null}" "$CAPTURE/warned" >"$CAPTURE/guest-warned" ||
            status=$?
        test "$status" = 1
        touch "$CAPTURE/kernel-checked"
    ) 2>"$CAPTURE/guest-errors"
    timeout -k 2 10 "$REAL_VX" machine exec "$3" -- cat /tmp/pytest.log >"$CAPTURE/pytest-log" 2>&1
    timeout -k 2 10 "$REAL_VX" machine logs "$3" >"$CAPTURE/console" 2>&1
    exit 0
fi
if [[ $1 == machine && $2 == stop && ${4:-} == --force ]]; then
    # A requested stop unlinks the worker's own log. Read only local files
    # here, including the last VMM lines if the run ended before teardown.
    find /run/virtax/vmm -name '*.log' -type f \
        -exec tail -n 80 {} + >"$CAPTURE/vmm"
    # Preserve the owner of the empty file made by the unprivileged reader.
    find /run/virtax/vmm -name '*.log' -type f \
        -exec awk '/job rewound/ {print FILENAME "\t" $0}' {} + >"$CAPTURE/live-returns" ||
        : >"$CAPTURE/live-returns"
fi
exec "$REAL_VX" "$@"
