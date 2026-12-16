#!/bin/bash
# Builds the test app and renders the documentation images in ../docs.
# Uses offline fixtures and the fake DGX only. No reservation, account or network.
set -eu
cd "$(dirname "$0")"
bash build.sh test
testapp=".build/Sparkling Local Test.app/Contents/MacOS/Sparkling"
out=../docs/images
mkdir -p "$out"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir -p "$work/empty/Exports" "$work/live/Exports"
/usr/bin/python3 -B -c 'from test_session_mac import setup; from pathlib import Path; import sys; setup(Path(sys.argv[1]))' "$work/live"
shot() { # name fixture flags...
    local name=$1 fixture=$2; shift 2
    cat tests/shots/common.js "tests/shots/$name.js" > "$work/$name.js"
    "$testapp" "$work/$name.png" "$work/$name.js" --fixture "$fixture" --after "$@"
}
shot first-run "$work/empty"
shot connect "$work/empty"
shot sample "$work/empty" --sample
shot live "$work/live"
cache="$work/cache"
for name in first-run connect sample live; do
    swift -module-cache-path "$cache" tests/frame.swift "$work/$name.png" "$out/$name.png"
done
swift -module-cache-path "$cache" tests/frame.swift "$work/sample.png" "$out/hero.png" hero
mkdir "$work/icon.iconset"
swift -module-cache-path "$cache" Icon.swift "$work/icon.iconset" "$work/AppIcon.icns"
cp "$work/icon.iconset/icon_128x128@2x.png" "$out/icon.png"
echo "Images in $out"
