#!/usr/bin/env bash
# A copy of the page for any plain web server. It opens even when the machines
# are off, and then shows recordings and says so.
#
#     demo/static.sh OUT [SERVER]
#
# SERVER is where the machines are. Without it the copy only has recordings.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
out=${1:?give a folder to write to}
server=${2:-}

mkdir -p "$out"
cp -R "$here/page/." "$out"
cp "$here/shop/changes.json" "$out"
cp "$here/page/recorded/files.json" "$out"
if [[ -z $server ]]; then
    sed -i 's|<meta charset="utf-8">|&\n  <meta name="recordings" content="only">|' "$out/index.html"
else
    sed -i "s|<meta charset=\"utf-8\">|&\n<meta name=\"live\" content=\"$server\">|" "$out/index.html"
fi
