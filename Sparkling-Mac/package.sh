#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
stage=$(mktemp -d)
version=$(cat ../VERSION)
name="Sparkling-$version-Mac"
dir="$stage/$name"
mkdir -p "$dir" "$stage/check"
ditto --norsrc Sparkling.app "$dir/Sparkling.app"
cp README.md "$dir/"
ditto -c -k --norsrc --keepParent "$dir" "$stage/$name.zip"
# SPARKLING_NOTARY names a notarytool keychain profile (see README "Signed release").
# The app must then be signed with a Developer ID Application identity (build.sh SPARKLING_SIGN).
if [ -n "${SPARKLING_NOTARY:-}" ]; then
    codesign -dvv "$dir/Sparkling.app" 2>&1 | grep >/dev/null '^Authority=Developer ID Application:' \
        || { echo "Notarization needs a Developer ID Application signature. Rebuild with SPARKLING_SIGN." >&2; exit 1; }
    codesign -dvv "$dir/Sparkling.app" 2>&1 | grep >/dev/null 'flags=0x10000(runtime)' || { echo "Hardened runtime missing." >&2; exit 1; }
    result=$(xcrun notarytool submit "$stage/$name.zip" --keychain-profile "$SPARKLING_NOTARY" --wait --output-format json)
    status=$(/usr/bin/python3 -c 'import json,sys; print(json.loads(sys.argv[1])["status"])' "$result")
    id=$(/usr/bin/python3 -c 'import json,sys; print(json.loads(sys.argv[1])["id"])' "$result")
    echo "Notarization $id: $status"
    if [ "$status" != Accepted ]; then
        xcrun notarytool log "$id" --keychain-profile "$SPARKLING_NOTARY" >&2 || true
        echo "Notarization: $status" >&2; exit 1
    fi
    # Staple the ticket so Gatekeeper accepts the app offline, then zip the stapled app.
    xcrun stapler staple "$dir/Sparkling.app"
    rm "$stage/$name.zip"
    ditto -c -k --norsrc --keepParent "$dir" "$stage/$name.zip"
fi
unzip -tq "$stage/$name.zip"
ditto -x -k "$stage/$name.zip" "$stage/check"
app="$stage/check/$name/Sparkling.app"
codesign --verify --deep --strict --verbose=2 "$app"
if [ -n "${SPARKLING_NOTARY:-}" ]; then
    xcrun stapler validate "$app"
    spctl --assess --type execute --verbose=2 "$app" 2>&1 | tee /dev/stderr | grep >/dev/null 'source=Notarized Developer ID'
fi
plutil -lint "$app/Contents/Info.plist"
test -x "$app/Contents/MacOS/Sparkling"
resources="$app/Contents/Resources"
cmp index.html "$resources/index.html"
for f in reader.py desktop.py tunnel.py; do cmp "$f" "$resources/core/$f"; done
cmp fingerprint "$resources/core/fingerprint.py"
cmp askpass.sh "$resources/core/fingerprint"
test -x "$resources/core/fingerprint"
# The private runtime: one signed helper, one library, the standard library archive.
worker="$app/Contents/MacOS/SparklingWorker"
test -x "$worker"
test -s "$resources/python313.zip" -a -s "$resources/Python-LICENSE.txt"
# Nothing may point at the build machine: only system libraries or the app itself.
if otool -L "$worker" "$app/Contents/Frameworks/libpython3.13.dylib" | grep -v ':$' \
    | grep -vE '^\s+(@executable_path/|/usr/lib/|/System/Library/)'; then
    echo "Runtime links outside the app" >&2; exit 1
fi
set +e; "$worker" python -c 1; code=$?; set -e
test "$code" = 64
set +e; "$resources/core/fingerprint" "Password:"; code=$?; set -e
test "$code" = 1
for f in python notebook science pytorch; do cmp "../Sparkling/profiles/$f.json" "$resources/core/profiles/$f.json"; done
for source in labport transfer environments storage session onboarding; do
    cmp "../Sparkling/$source.py" "$resources/core/$source.py"
done
test "$(find "$resources" -type f | wc -l | tr -d ' ')" = 27
HOME="$stage/check" "$worker" reader <<<'{"action":"list"}' | grep -F '"projects": []'
test "$(plutil -extract CFBundleShortVersionString raw "$app/Contents/Info.plist")" = "$version"
/usr/bin/python3 -B sample.py "$stage/reference"
diff -r "$stage/reference" "$resources/core/Sample"
cp "$stage/$name.zip" "../$name.zip"
cmp "$stage/$name.zip" "../$name.zip"
shasum -a 256 "../$name.zip"
