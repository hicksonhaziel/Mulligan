#!/bin/bash
# On this otherwise idle worker, read the guest kernel after session teardown
# and before the final stop. Always forward stop, even if a check fails.
set -u
if [[ $1 == machine && $2 == stop && ${4:-} == --force ]]; then
    (
        set -e
        test ! -e "$CAPTURE/kernel"
        "$REAL_VX" machine exec "$3" -- uname -r >"$CAPTURE/release"
        "$REAL_VX" machine exec "$3" -- dmesg >"$CAPTURE/kernel"
        test -s "$CAPTURE/kernel"
        if grep -Eqi 'WARNING:|BUG:|detected stalls|kernel panic|soft lockup' "$CAPTURE/kernel"; then
            exit 1
        fi
        # The worker unlinks the log of a VMM that it stops on request.
        find /run/virtax/vmm -name '*.log' -type f \
          -exec awk '/job rewound/ {print FILENAME "\t" $0}' {} + >"$CAPTURE/live-returns"
        touch "$CAPTURE/kernel-checked"
    ) 2>"$CAPTURE/guest-errors"
    # Keep any diagnostics on the private worker for failed experiments.
    "$REAL_VX" machine exec "$3" -- cat /tmp/pytest.log >"$CAPTURE/pytest-log" 2>&1
    "$REAL_VX" machine logs "$3" >"$CAPTURE/console" 2>&1
fi
exec "$REAL_VX" "$@"
