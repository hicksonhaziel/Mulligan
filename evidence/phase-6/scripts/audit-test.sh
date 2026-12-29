#!/bin/bash
# Run without systemd or root. Only the temporary copies see the stand-ins.
set -euo pipefail
cd "$(dirname "$0")"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cp audit.sh "$tmp/"
cd "$tmp"
cat >systemctl <<'EOF'
#!/bin/bash
case "$1 $2" in
    'is-active --quiet') [[ $3 != "${DOWN:-}" ]] ;;
    'show apt-'*) if [[ $2 == "${ON:-}" ]]; then echo active; else echo inactive; fi ;;
    'show virtax-storage.service') echo "${STORAGE-125}" ;;
    'show virtax-worker.service') echo "${WORKER-230}" ;;
    *) exit 2 ;;
esac
EOF
printf '#!/bin/sh\necho tsc\n' >cat
printf '#!/bin/sh\ntest "$2" = ./rewind || test "$2" = dmesg\n' >sudo
chmod +x systemctl cat sudo
export PATH="$tmp:$PATH"
bash audit.sh begin >/dev/null
bash audit.sh check >log
grep 'start times unchanged' log
for fault in ON=apt-daily.timer ON=apt-daily-upgrade.timer ON=apt-daily-upgrade.service \
    STORAGE=126 WORKER=231 DOWN=virtax-storage.service DOWN=virtax-worker.service WORKER=; do
    if env "$fault" bash audit.sh check >log 2>&1; then
        echo "missed $fault"
        exit 1
    fi
    echo "refused $fault"
done
bash audit.sh check >/dev/null
