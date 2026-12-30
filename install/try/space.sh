#!/bin/bash
# Report the physical backing as well as the virtual device. A low reading
# ends this job before any further VM starts.
set -euo pipefail
[[ ${GITHUB_ACTIONS:-} == true && ${RUNNER_ENVIRONMENT:-} == github-hosted ]]
[[ $1 == "$RUNNER_TEMP"/trial.* && $UID != 0 ]]
if test -s "$1/backing"; then
    volume=$(cat "$1/backing")
    [[ $volume == /var/lib/mulligan.*/backing ]]
    sudo -n df -Bm --output=size,avail /var/lib "$volume" /var/lib/virtax
    free=$(sudo -n df -Bm --output=avail "$volume" | tail -1 | tr -dc 0-9)
    if ((free < 3072)); then
        echo 'Less than 3 GiB left in the reserved backing file' >&2
        exit 1
    fi
fi
