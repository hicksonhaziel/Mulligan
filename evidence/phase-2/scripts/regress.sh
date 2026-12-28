#!/bin/bash
# Run in Ubuntu after the read-only cases. The separate carry disk is writable.
set -euo pipefail
cd ~/phase0
test "$(cat /sys/devices/system/clocksource/clocksource0/current_clocksource)" = tsc
test -z "$(pgrep -x rewind_lab || true)"
source ../phase2/host.sh
host_start
date -u
uname -r
sha256sum ../phase2/{virtax_vmm,carry,save_cost} guest/{vmlinuz,root.ext4}
sudo -n timeout 120 ../phase2/virtax_vmm --ignored --nocapture --test-threads=1 \
    vm::arch::x86_64::state::tests::on_kvm
sudo -n timeout 120 ../phase2/virtax_vmm --ignored --nocapture --test-threads=1 vm::vcpu::settle_tests::
test -e /sys/module/virtax_host
test ! -e /sys/module/virtax_host/parameters/fail_writebacks
test -c /dev/vhost-net
tap=phase0tap
if ip link show "$tap" >/dev/null 2>&1 || ip -4 route show | grep -q '^10\.99\.0\.0/24'; then
    echo 'Test network in use' >&2
    exit 1
fi
sudo -n ip tuntap add dev "$tap" mode tap multi_queue vnet_hdr
trap 'sudo -n ip link del "$tap"; host_finish || exit 1' EXIT
sudo -n ip addr add 10.99.0.1/24 dev "$tap"
sudo -n ip link set "$tap" up
boot=(VIRTAX_TRY_KERNEL="$PWD/guest/vmlinuz" VIRTAX_TRY_ROOT="$PWD/guest/root.ext4" VIRTAX_TRY_TAP="$tap")
for busy in 0 1; do
    echo "save_cost VIRTAX_TRY_BUSY=$busy"
    sudo -n env "${boot[@]}" VIRTAX_TRY_BUSY="$busy" timeout 240 ../phase2/save_cost --ignored --nocapture
done
echo 'carry VIRTAX_TRY_MODULE=1'
sudo -n env "${boot[@]}" VIRTAX_TRY_MODULE=1 VIRTAX_TRY_ADDRESS=10.99.0.2 timeout 300 ../phase2/carry --ignored --nocapture --test-threads=1
date -u
