#!/bin/bash
# Run only in the temporary directory of a fresh GitHub-hosted runner.
# The official installer uses SSH, even for a single node. Give it its
# own loopback listener, user key, host key and known-hosts file here.
set -euo pipefail
[[ ${GITHUB_ACTIONS:-} == true && ${RUNNER_ENVIRONMENT:-} == github-hosted ]]
[[ $PWD == "$RUNNER_TEMP"/trial.* && $UID != 0 && -f cluster.toml ]]
umask 077
unset XDG_RUNTIME_DIR
work=$PWD
mkdir private
cd private
ssh-keygen -q -t ed25519 -N '' -f host
ssh-keygen -q -t ed25519 -N '' -f client
printf 'trial %s\n' "$(cat host.pub)" >known_hosts
cat >server.conf <<EOF
AddressFamily inet
ListenAddress localhost
Port 22342
HostKey $PWD/host
PidFile $PWD/sshd.pid
AllowUsers $(id -un)
PermitRootLogin no
PasswordAuthentication no
KbdInteractiveAuthentication no
UsePAM yes
AuthenticationMethods publickey
AuthorizedKeysFile $PWD/client.pub
AllowTcpForwarding local
AllowAgentForwarding no
X11Forwarding no
EOF
cat >client.conf <<EOF
Host trial
    HostName localhost
    AddressFamily inet
    HostKeyAlias trial
    User $(id -un)
    Port 22342
    BatchMode yes
    IdentitiesOnly yes
    IdentityFile $PWD/client
    UserKnownHostsFile $PWD/known_hosts
    StrictHostKeyChecking yes
EOF
# Only the installer gets this configuration. The runner user's own
# SSH files do not change.
cat >ssh <<'CLIENT'
#!/bin/sh
exec /usr/bin/ssh -F "$TRIAL_SSH_CONFIG" "$@"
CLIENT
chmod 700 ssh
export TRIAL_SSH_CONFIG=$PWD/client.conf
export PATH=$PWD:$PATH
sudo -n mkdir -p /run/sshd
sudo -n /usr/sbin/sshd -t -f "$PWD/server.conf"
sudo -n systemd-run --quiet --unit=mulligan-ssh --property=Type=exec \
    /usr/sbin/sshd -D -e -f "$PWD/server.conf"
trap 'sudo -n systemctl stop mulligan-ssh' EXIT
timeout 10 bash -c 'until systemctl -q is-active mulligan-ssh && test -s "$1"; do sleep .1; done' bash "$PWD/sshd.pid"
ssh trial sudo -n true
cd "$work"
for stage in preview install; do
    options=()
    if [[ $stage == preview ]]; then options+=(--dry-run); fi
    echo "virtax 0.1.25 $stage"
    if ! ./virtax-install-linux-x86_64 up cluster.toml "${options[@]}" >"$stage.log" 2>&1; then
        # The install log may contain private configuration. Classify
        # expected host limitations without copying it into the job log.
        for reason in 'kernel' 'headers' 'driver' 'DKMS' 'apt' 'space' 'free' \
            'memory' 'SSH' 'failed to download' 'timed out' 'connection refused'; do
            if grep -iqF "$reason" "$stage.log"; then echo "Log mentions $reason"; fi
        done
        exit 1
    fi
done
test -s .virtax-state/api-key
