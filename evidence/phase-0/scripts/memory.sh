#!/usr/bin/env bash
# Run in the Ubuntu lab after a verified Boxd checkpoint for this module.
run=$1
mode=${run%-tail}
set -euo pipefail
cd ~/phase0/"$mode"
test "$(uname -r)" = 7.0.0-56-generic
test "$(modinfo -F vermagic ./virtax_host.ko | cut -d' ' -f1)" = "$(uname -r)"
test ! -e /sys/module/virtax_host
sha256sum ./memory ./virtax_host.ko
echo "mode=$mode"; uname -r; date -u
args=()
settings=()
limit=1800
case "$run" in
hooks) limit=600 ;;
hooks-tail)
    args=(locking:: merge:: moving:: reading:: release:: removal:: storage_device::)
    ;;
stock)
    # common::striped needs an even division over four memories.
    settings=(VIRTAX_TRY_THREADS=8)
    ;;
*) exit 2 ;;
esac
echo "run=$run timeout=$limit ${settings[*]}"
case "$mode" in
hooks) modinfo -F parm ./virtax_host.ko | grep ':for tests:' | head -1 ;;
stock)
    if modinfo -F parm ./virtax_host.ko | grep ':for tests:'; then exit 1; fi
    while read -r name; do
      case "$name" in ''|'#'*) continue ;; esac
      ./memory --ignored --list | grep -Fx "$name: test" >/dev/null
      args+=(--skip "$name")
    done < ~/virtax/worker/kernel/tests/memory/hooked
    echo "upstream tests requiring hooks: $(("${#args[@]}" / 2))"
    ;;
*) exit 2 ;;
esac
mkdir -p work
sudo -n insmod ./virtax_host.ko
grep '^virtax_host ' /proc/modules | cut -d' ' -f1-5
sudo -n env "${settings[@]}" VIRTAX_TRY_DIR="$PWD/work" VIRTAX_TRY_FREEZE_MIB=512 timeout "$limit" ./memory --ignored --nocapture --test-threads 1 "${args[@]}"
if test "$run" = hooks-tail; then
    echo "Additional diagnostic on the hooks build with VIRTAX_TRY_THREADS=8"
    sudo -n env VIRTAX_TRY_DIR="$PWD/work" VIRTAX_TRY_THREADS=8 timeout 120 ./memory --ignored --nocapture --exact faults::faults_scale_across_threads_and_memories
fi
if test "$mode" = hooks; then sudo -n rmmod virtax_host; echo 'unloaded hooks'; fi
date -u
