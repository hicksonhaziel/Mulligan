#!/bin/bash
# Follow docs/install.md, section 3, on the lab. Runs on the build machine.
set -euo pipefail
umask 077
single="$HOME/lab/single"; addr=$(awk -F'"' '/^at =/{print $2; exit}' "$single/cluster.toml")
socket="$single/first-$$.sock"
ssh -fNM -o ExitOnForwardFailure=yes -o BatchMode=yes -S "$socket" -L "127.0.0.1:7400:$addr:7400" phase0-lab
trap 'ssh -S "$socket" -O exit phase0-lab >/dev/null 2>&1 || true' EXIT
export VIRTAX_API=127.0.0.1 VIRTAX_API_KEY=$(cat "$single/.virtax-state/api-key")
vx() { echo "\$ vx $*" >&2; "${VX:-vx}" "$@"; }
server() { ssh -n phase0-lab "$@"; }
disk=$(vx disk from-image docker.io/library/alpine:3.24 --name first-boot | awk '/ID:/{print $2}'); vx disk wait $disk
machine=$(vx machine create $disk --name first --cpus 1 --memory 1G -- sleep 3600 | awk '/ID:/{print $2; exit}')
vx machine wait $machine running
vx machine stop $machine
vx machine wait $machine stopped
server "echo manual | sudo tee /run/virtax/rewind/$machine"
vx machine start $machine
vx machine wait $machine running
vx machine exec $machine -- sh -c 'echo before > /root/note; sync'
coproc tool { ssh phase0-lab "sudo virtax-rewind /run/virtax/vmm $machine"; }
pid=$tool_PID
say() { local line; [[ $1 == ready ]] || echo "$1" >&"${tool[1]}"; read -r -t 60 line <&"${tool[0]}"; echo "tool> $line"; }
say ready; say mark
vx machine exec $machine -- sh -c 'echo after > /root/note; rm -rf /etc /usr; sync'
vx machine exec $machine -- sh -c 'cat /root/note; ls /etc | wc -l' || echo "broken as planned"
say rewind
vx machine exec $machine -- sh -c 'cat /root/note; ls /etc | wc -l'
say unmark
exec {tool[1]}>&-; wait $pid; echo "tool ended $?"
vx machine stop $machine; vx machine wait $machine stopped
server "sudo rm /run/virtax/rewind/$machine"
vx machine remove $machine --disks boot
echo first rewind done
