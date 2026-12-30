#!/bin/bash
# A bounded scratch disk for two tiny guests, one at a time. Both loop
# mounts live on the disposable runner and go away with the job.
set -euo pipefail
[[ ${GITHUB_ACTIONS:-} == true && ${RUNNER_ENVIRONMENT:-} == github-hosted ]]
[[ $1 == "$RUNNER_TEMP"/trial.* && $UID != 0 && ! -e /var/lib/virtax ]]
available() { df -Bm --output=avail "$1" | tail -1 | tr -dc 0-9; }
free=$(available /var/lib)
echo "Host before the demo, $free MiB available"
if ((free >= 36864)); then
    echo 'Using the host file system'
    exit 0
fi
# A stock worker needs a volume with 20 GiB free for its layers. This
# small demo uses thin provisioning, with a hard physical bound. Allocate
# the whole backing file up front and leave at least 3 GiB for Ubuntu.
if ((free < 10240)); then
    echo 'Need 10 GiB free on the runner' >&2
    exit 1
fi
base=$(sudo -n mktemp -d /var/lib/mulligan.XXXXXX)
bound=$base/backing
sudo -n mkdir "$bound" /var/lib/virtax
sudo -n fallocate -l 7G "$base/reserved"
sudo -n mkfs.ext4 -q -F -m0 -E nodiscard "$base/reserved"
sudo -n mount -o loop,nosuid,nodev "$base/reserved" "$bound"
sudo -n truncate -s 36G "$bound/worker"
sudo -n mkfs.ext4 -q -F -m0 -i 65536 -E nodiscard "$bound/worker"
sudo -n mount -o loop,nosuid,nodev "$bound/worker" /var/lib/virtax
printf '%s\n' "$bound" >"$1/backing"
echo 'Thin demo volume, 36 GiB logical on 7 GiB reserved'
sudo -n df -Bm --output=size,avail /var/lib "$bound" /var/lib/virtax
