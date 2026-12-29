#!/bin/bash
# One case at a time on the isolated, otherwise empty Ubuntu host.
set -euo pipefail
cd -- "$(dirname -- "$0")"
test "$(uname -r)" = 7.0.0-56-generic
test "$(cat /sys/devices/system/clocksource/clocksource0/current_clocksource)" = tsc
test -e /sys/module/virtax_host
test ! -e /sys/module/virtax_host/parameters/fail_writebacks
test -z "$(pgrep -x rewind_lab || true)"
source ../phase2/host.sh
host_start
trap 'host_finish || exit 1' EXIT
date -u
uname -r
sha256sum virtax_vmm rewind_lab mulligan-host ../phase1/vmlinuz
echo "CASE $*"
case "$1" in
  flush)
    for fault in clean tlb; do
      rc=0
      echo "PROBE $fault"
      sudo -n env VIRTAX_TRY_CASE="$fault" timeout 10 ./virtax_vmm \
        --ignored --nocapture restoring_a_live_processor || rc=$?
      echo "exit $rc"
      if [[ $fault == clean ]]; then test "$rc" = 0; else test "$rc" = 101; fi
    done
    exit 0 ;;
  pressure)
    sudo -n timeout 120 ./virtax_vmm --ignored --nocapture restore_after_evicting_the_hot_set
    exit 0 ;;
esac
cmd=(./rewind_lab --ignored --nocapture --test-threads=1 --exact the_same_process_returns_to_its_mark)
extra=()
case_name=$1
case "$1" in
  notebook|curve)
    case_name=notebook
    root=notebook.ext4
    cmd=(./mulligan-host lab ./rewind_lab)
    extra=("MULLIGAN_POLICY=$2" "MULLIGAN_ROUNDS=$3")
    if [[ $1 == curve ]]; then
      test "$3" = 85
      extra+=(MULLIGAN_CURVE=1)
    fi ;;
  disk-all|disk-hot) root=../phase3/template.ext4 ;;
  wide|fall) root=../phase2/framed.ext4 ;;
  two|speed-all|speed-runs|speed-hot|speed-pair) root=../phase2/load.ext4 ;;
  *) exit 2 ;;
esac
test -f "$root" && test ! -L "$root"
sha256sum "$root"
tmp=$(mktemp -d "volume.XXXXXXXX")
backing=$tmp/root.ext4
sudo -n env VIRTAX_TRY_CASE="$case_name" VIRTAX_TRY_KERNEL="$PWD/../phase1/vmlinuz" \
    VIRTAX_TRY_ROOT="$PWD/$root" VIRTAX_TRY_BACKING="$PWD/$backing" "${extra[@]}" \
    timeout 3600 "${cmd[@]}"
if [[ $case_name == disk-* || $case_name == notebook ]]; then
  test -f "$backing" && test ! -L "$backing"
  original=$(sudo -n sha256sum "$backing")
  echo "$original"
  if [[ $case_name == disk-* ]]; then
    sudo -n python3 -I ./root_check.py frozen "$backing"
    sudo -n sha256sum -c - <<<"$original"
  fi
fi
date -u
