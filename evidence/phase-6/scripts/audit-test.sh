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

# KVM's register warnings. Only a known register with a known value passes.
kernel() { printf '#!/bin/sh\ntest "$2" = ./rewind || printf "%%s" "$LINES_NOW"\n' >sudo; }
kernel
say() { printf '[%5d.000001] kvm_amd: kvm [%d]: vcpu0, guest rIP: 0x%x Unhandled %s\n' "$1" "$1" "$1" "$2"; }
known=$(say 7 'WRMSR(0xc0010115) = 0x0'; say 8 'RDMSR(0xc0011029)')
printf '%s\n[    9.1] eth0: link up\n' "$known" | bash audit.sh registers >registers
test "$(wc -l <registers)" = 2
judge() { LINES_NOW=$1$'\n' KNOWN_WARNINGS=$2 bash audit.sh check >log 2>&1; }
judge "$(say 41 'WRMSR(0xc0010115) = 0x0'; say 42 'RDMSR(0xc0011029)')" registers
grep -q 'unchanged virtax 2, left out by the kernel 0$' log
grep -q 'New host warnings 0$' log
echo "passed two known registers"
limit='[   43.0] kvm_pr_unimpl_wrmsr: 17 callbacks suppressed'
judge "$(say 41 'RDMSR(0xc0011029)'; echo "$limit"; echo "$limit")" registers
grep -q 'unchanged virtax 1, left out by the kernel 34$' log
grep -q 'New host warnings 0$' log
echo "counted what the kernel left out"
refuse() {
    if judge "$2" "$3"; then
        echo "missed $1"
        exit 1
    fi
    echo "refused $1"
}
refuse 'another value' "$(say 41 'WRMSR(0xc0010115) = 0x1')" registers
refuse 'another register' "$(say 41 'WRMSR(0xc0010116) = 0x0')" registers
refuse 'a known register without the list' "$(say 41 'RDMSR(0xc0011029)')" ''
refuse 'a count without the list' "$limit" ''
refuse 'a count of something else' '[   43.0] net_ratelimit: 17 callbacks suppressed' registers
refuse 'a kernel bug' '[   41.0] BUG: soft lockup' registers
refuse 'a longer line' "$(say 41 'RDMSR(0xc0011029) and more')" registers
