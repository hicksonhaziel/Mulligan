#!/usr/bin/env bash
# Run in the isolated Ubuntu lab with the stock build loaded.
set -euo pipefail
cd ~/phase0
test "$(uname -r)" = 7.0.0-56-generic
test -e /sys/module/virtax_host
test ! -e /sys/module/virtax_host/parameters/fail_writebacks
test -c /dev/vhost-net
tap=phase0tap
if ip link show "$tap" >/dev/null 2>&1 || ip -4 route show | grep -q '^10\.99\.0\.0/24'; then
    echo 'Test network in use' >&2
    exit 1
fi
sudo -n ip tuntap add dev "$tap" mode tap multi_queue vnet_hdr
trap 'sudo -n ip link del "$tap"' EXIT
sudo -n ip addr add 10.99.0.1/24 dev "$tap"
sudo -n ip link set "$tap" up
boot=(VIRTAX_TRY_KERNEL="$PWD/guest/vmlinuz" VIRTAX_TRY_ROOT="$PWD/guest/root.ext4" VIRTAX_TRY_TAP="$tap")
date -u
uname -r
sha256sum ./save_cost ./carry guest/{vmlinuz,root.ext4}
for busy in 0 1; do
    echo "save_cost VIRTAX_TRY_BUSY=$busy"
    sudo -n env "${boot[@]}" VIRTAX_TRY_BUSY="$busy" timeout 240 ./save_cost --ignored --nocapture
done
echo 'carry VIRTAX_TRY_MODULE=1'
sudo -n env "${boot[@]}" VIRTAX_TRY_MODULE=1 VIRTAX_TRY_ADDRESS=10.99.0.2 timeout 300 ./carry --ignored --nocapture --exact a_machine_saved_while_paused_carries_on_from_its_state
date -u
