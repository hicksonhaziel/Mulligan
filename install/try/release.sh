#!/bin/bash
# From an empty directory on the runner. The binaries are release assets.
set -euo pipefail
[[ ${GITHUB_ACTIONS:-} == true && ${RUNNER_ENVIRONMENT:-} == github-hosted ]]
[[ $PWD == "$RUNNER_TEMP"/trial.* && $UID != 0 ]]
url=https://github.com/boxd-sh/virtax/releases/download/v0.1.25
for name in virtax-install-linux-x86_64 vx-linux-x86_64.tar.gz; do
    curl --fail --silent --show-error --location --proto '=https' \
        --retry 3 --max-time 180 -o "$name" "$url/$name"
done
sha256sum --check <<'SUMS'
6f7b296535f7be5532ef36ec6c1cd4a7548fe6c234a964a369e7cb3bdd01fba4  virtax-install-linux-x86_64
b4ef6de687b9ef43fd5be8166d1b77f4efc59cdcb96f19af5be98f923cb58b11  vx-linux-x86_64.tar.gz
SUMS
tar xzf vx-linux-x86_64.tar.gz vx
chmod 755 virtax-install-linux-x86_64
sudo -n install -m755 vx /usr/local/bin/vx
