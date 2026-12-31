#!/bin/bash
# One disposable GitHub Ubuntu runner. No existing virtax installation.
set -euo pipefail
[[ ${GITHUB_ACTIONS:-} == true && ${RUNNER_ENVIRONMENT:-} == github-hosted ]]
[[ ${GITHUB_EVENT_NAME:-} == workflow_dispatch && $UID != 0 ]]
[[ ! -e /var/lib/virtax && ! -e /usr/local/bin/virtax-worker ]]
[[ ! -e /usr/local/bin/mulligan-host && ! -e /usr/local/bin/vx ]]
root=$PWD
scripts=$root/install/try
work=$(mktemp -d "$RUNNER_TEMP/trial.XXXXXX")
record=$root/receipts
mkdir "$record"
cp host.txt clock.txt programs.sha256 "$record/"
git rev-parse HEAD >"$record/revision.txt"
echo b273f3592f638126a77d538a1ad0b5312adf512f >>"$record/revision.txt"

# Check services before and after each suite. Keep even the installer
# output in the runner's private directory. Publish only the receipts.
sudo -n bash evidence/phase-6/scripts/quiet.sh
sudo -n apt-get update -qq
sudo -n apt-get install -y -qq --no-install-recommends openssh-server "linux-headers-$(uname -r)"
(cd "$work" && bash "$scripts/release.sh")
bash "$scripts/storage.sh" "$work" | tee "$record/space.txt"
(
    umask 077
    cd "$work"
    python3 "$scripts/cluster.py" "$root/out/single-node.example.toml" cluster.toml
    bash "$scripts/node.sh"
)
sha256sum /usr/local/bin/virtax-{worker,vmm} >"$work/original"
VIRTAX_API=$(python3 -c 'import sys,tomllib;print(tomllib.load(open(sys.argv[1],"rb"))["cluster"]["at"])' "$work/cluster.toml")
VIRTAX_API_KEY=$(cat "$work/.virtax-state/api-key")
export VIRTAX_API VIRTAX_API_KEY
bash "$scripts/before.sh" "$work" "$record"
export KNOWN_WARNINGS=$work/known-registers KNOWN_GUEST=$work/known-guest
sudo -n bash install/worker.sh out
restore() {
    sudo -n bash install/worker.sh --undo
    sha256sum --check "$work/original"
    echo "Release worker and VMM restored" >>"$record/completed.txt"
}
trap restore EXIT
sudo -n install -m755 out/mulligan-host /usr/local/bin/mulligan-host
bash "$scripts/proof.sh" "$work" "$root/out/mulligan-agent" \
    "$root/pytest-mulligan/.venv/bin/python" "$record"
sudo -n virtax-rewind inventory 0 0 | tee "$record/completed.txt"
bash "$scripts/space.sh" "$work" | tee -a "$record/space.txt"
