#!/bin/bash
# Redirect as the unprivileged owner of the private results directory.
# shellcheck disable=SC2024
# From a clean checkout on a disposable installed worker, with the venv's
# Python, vx, mulligan-host and the built agent. One new directory per run.
set -euo pipefail
umask 077
name=$1
dest=$2
agent=$(realpath "$3")
py=$(realpath -s "$4")
bundle=${5:-}
root=$PWD
tools=$root/evidence/causes/scripts
mkdir "$dest"
dir=$(realpath "$dest")
mkdir "$dir/tools"
install -m 755 "$tools/watch.sh" "$dir/tools/vx"
cp evidence/phase-6/scripts/audit.sh "$dir/"
ln -s "$(command -v virtax-rewind)" "$dir/rewind"
begin() {
    bash "$dir/audit.sh" "$1"
    for thing in machine disk; do
        vx --json "$thing" list | python3 -c '
import sys, json
print(*sorted(x["id"] for x in json.load(sys.stdin)[sys.argv[1]+"s"]))' "$thing" >"$dir/$1-$thing"
    done
    sudo -n find /run/virtax/rewind -maxdepth 1 -type f -printf '%f\n' | sort >"$dir/$1-settings"
    sudo -n find /run/virtax/vmm -name '*.log' -type f \
      -exec awk '/job rewound/ {print FILENAME "\t" $0}' {} + >"$dir/$1-returns"
}
begin begin >"$dir/audit.log"
: >"$dir/live-returns"
cmd=("$py" -u -m mulligan run docker.io/library/python:3.12-slim
     examples/leaky-suite --agent "$agent" --prove --json)
expect=0
case $name in
    shop) cmd+=(--verify-every 10); expect=1 ;;
    control)
        printf '%s\n' '["test_shop.py::test_price","test_shop.py::test_receipt"]' >"$dir/order"
        cmd+=(--order "$dir/order" --verify-every 1)
        ;;
    postgres|leftovers|tortoise|seed|given)
        cmd=("$py" -u "$tools/cases.py" "$name" "$agent" "$bundle")
        ;;
    agent)
        cmd=("$py" -u examples/agent/try_shop.py --agent "$agent"
            --record "$dir/private-trials" --json)
        ;;
    project)
        cmd=("$py" -u "$root/evidence/projects/scripts/cases.py"
            "${6:?project}" "$agent" "${bundle:?interpreter}" "${7:?trees}")
        ;;
    rows)
        cmd=("$py" -u -m mulligan run docker.io/library/python:3.12-slim
            examples/shared-rows --agent "$agent" --prove --json --verify-every 3)
        expect=1
        ;;

    *) exit 2 ;;
esac
status=0
sudo -n --preserve-env=VIRTAX_API,VIRTAX_API_KEY \
    env CAPTURE="$dir" KNOWN_GUEST="${KNOWN_GUEST:-}" REAL_VX="$(command -v vx)" PATH="$dir/tools:$PATH" \
    PYTHONPATH="$root/pytest-mulligan" \
    "${cmd[@]}" >"$dir/result.jsonl" 2>"$dir/error" || status=$?
begin check >>"$dir/audit.log"
for thing in machine disk settings; do
    cmp "$dir/begin-$thing" "$dir/check-$thing"
done
echo "Machine, disk and setting IDs unchanged" >>"$dir/audit.log"
echo "exit $status" >>"$dir/audit.log"
test "$status" = "$expect"
test ! -s "$dir/error"
test -f "$dir/kernel-checked"
sudo -n cat "$dir/release" >>"$dir/audit.log"
echo 'Guest kernel checked' >>"$dir/audit.log"
if [[ $name == project ]]; then
    python3 "$tools/capture.py" "$dir" "$6"
else
    python3 "$tools/capture.py" "$dir"
fi
wc -l "$dir/returns.raw"
