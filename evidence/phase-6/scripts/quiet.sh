#!/bin/bash
# Run as root on the disposable Ubuntu install before replacing the binaries.
set -euo pipefail
systemctl disable --now apt-daily.timer apt-daily-upgrade.timer
systemctl stop apt-daily-upgrade.service apt-daily.service
install -d /etc/needrestart/conf.d
printf '%s\n' '$nrconf{override_rc}{qr(^virtax-)} = 0;' '1;' > /etc/needrestart/conf.d/mulligan.conf
