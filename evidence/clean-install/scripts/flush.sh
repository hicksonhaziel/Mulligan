#!/bin/bash
# On the outer server: KVM's own counts for the Ubuntu machine, around 100 jobs.
d=$(sudo sh -c "ls -d /sys/kernel/debug/kvm/*-*"); [ $(wc -w <<<"$d") = 1 ] || { echo "not one virtual machine: $d"; exit 1; }
sudo -n true
read_() { sudo sh -c "cd $d; echo \$(date +%s%N) \$(cat nested_run tlb_flush exits remote_tlb_flush)"; }
show() { python3 -I - "$1" "$2" "$3" <<'P'
import sys
a,b=[list(map(int,x.split())) for x in sys.argv[2:4]]
t,n,f,e,r=[y-x for x,y in zip(a,b)]
print(f"{sys.argv[1]:<16} {t/1e9:6.2f} s  nested_run {n:>8}  tlb_flush {f:>8}  exits {e:>8}  remote_tlb_flush {r:>5}  flushes/nested_run {f/n if n else float('nan'):.3f}")
P
}
uname -r; grep -m1 'model name' /proc/cpuinfo; grep -H . /sys/module/kvm_amd/parameters/{nested,npt,vgif,vnmi} 2>/dev/null
for round in 1 2 3; do
  [ $round = 1 ] || ssh phase0-lab "bash ~/restart.sh jobs" >/dev/null
  coproc J { ssh phase0-lab "sudo ~/m6/.venv/bin/python ~/hundred.py \$(cat ~/jobs.id)"; }
  read -t 60 l <&${J[0]}; [ "$l" = ready ] || { echo "no ready: $l"; exit 1; }
  sleep 1; a=$(read_); sleep 2; b=$(read_); show "idle, round $round" "$a" "$b"
  a=$(read_); echo >&${J[1]}; read -t 60 l <&${J[0]}; b=$(read_); echo "  $l"; show "100 jobs, $round" "$a" "$b"
  echo >&${J[1]}; wait $J_PID; echo "  runner ended $?"
done
