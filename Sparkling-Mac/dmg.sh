#!/bin/bash
# Builds ../Sparkling-<version>-Mac.dmg from Sparkling.app. Run build.sh first.
# SPARKLING_SIGN and SPARKLING_NOTARY work as in build.sh and package.sh: with both,
# the app and the disk image are each notarized and stapled, so the first launch
# also passes Gatekeeper offline after the app is dragged to Applications.
set -euo pipefail
cd "$(dirname "$0")"
version=$(cat ../VERSION)
name="Sparkling-$version-Mac"
identity="${SPARKLING_SIGN:--}"
notary="${SPARKLING_NOTARY:-}"
stage=$(mktemp -d)
cleanup() {
    for mount in "$stage/rw-mount" "$stage/check-mount"; do
        if [ -d "$mount" ]; then hdiutil detach -quiet -force "$mount" 2>/dev/null || true; fi
    done
    rm -rf "$stage"
}
trap cleanup EXIT

notarize() {
    local result status id
    result=$(xcrun notarytool submit "$1" --keychain-profile "$notary" --wait --output-format json)
    status=$(/usr/bin/plutil -extract status raw -o - - <<<"$result")
    id=$(/usr/bin/plutil -extract id raw -o - - <<<"$result")
    echo "Notarization $id: $status"
    if [ "$status" != Accepted ]; then
        xcrun notarytool log "$id" --keychain-profile "$notary" >&2 || true
        exit 1
    fi
}

test "$(plutil -extract CFBundleShortVersionString raw Sparkling.app/Contents/Info.plist)" = "$version"
source="$stage/source"
mkdir "$source"
ditto --norsrc Sparkling.app "$source/Sparkling.app"
codesign --verify --deep --strict "$source/Sparkling.app"
if [ -n "$notary" ]; then
    codesign -dvv "$source/Sparkling.app" 2>&1 | grep >/dev/null '^Authority=Developer ID Application:' \
        || { echo "Notarization needs a Developer ID Application signature. Rebuild with SPARKLING_SIGN." >&2; exit 1; }
    test "$identity" != "-" || { echo "Set SPARKLING_SIGN to sign the disk image." >&2; exit 1; }
    ditto -c -k --norsrc --keepParent "$source/Sparkling.app" "$stage/app.zip"
    notarize "$stage/app.zip"
    xcrun stapler staple -q "$source/Sparkling.app"
fi
ln -s /Applications "$source/Applications"
cp Sparkling.app/Contents/Resources/AppIcon.icns "$source/.VolumeIcon.icns"

# A writable image first, to mark the volume as having a custom icon.
size=$(( $(du -sm "$source" | cut -f1) + 16 ))
hdiutil create -quiet -volname Sparkling -fs HFS+ -format UDRW -size "${size}m" -srcfolder "$source" "$stage/rw.dmg"
hdiutil attach -quiet -nobrowse -noautoopen -readwrite -mountpoint "$stage/rw-mount" "$stage/rw.dmg"
# FinderInfo flags live at bytes 8-9; 0x0400 is kHasCustomIcon.
xattr -wx com.apple.FinderInfo 0000000000000000040000000000000000000000000000000000000000000000 "$stage/rw-mount"
rm -rf "$stage/rw-mount/.fseventsd"
hdiutil detach -quiet "$stage/rw-mount"
dmg="$stage/$name.dmg"
hdiutil convert -quiet "$stage/rw.dmg" -format ULFO -o "$dmg"
if [ "$identity" != "-" ]; then
    codesign --force --timestamp --sign "$identity" "$dmg"
fi
if [ -n "$notary" ]; then
    notarize "$dmg"
    xcrun stapler staple -q "$dmg"
fi

# Check what a student receives.
hdiutil verify -quiet "$dmg"
hdiutil attach -quiet -nobrowse -noautoopen -readonly -mountpoint "$stage/check-mount" "$dmg"
mount="$stage/check-mount"
test "$(ls "$mount" | tr '\n' ' ')" = "Applications Sparkling.app "
test "$(readlink "$mount/Applications")" = /Applications
test -s "$mount/.VolumeIcon.icns"
app="$mount/Sparkling.app"
codesign --verify --deep --strict "$app"
diff -r Sparkling.app/Contents/Resources "$app/Contents/Resources"
cmp Sparkling.app/Contents/MacOS/Sparkling "$app/Contents/MacOS/Sparkling"
cmp Sparkling.app/Contents/MacOS/SparklingWorker "$app/Contents/MacOS/SparklingWorker"
HOME="$stage" "$app/Contents/MacOS/SparklingWorker" reader <<<'{"action":"list"}' | grep -F '"projects": []'
if [ -n "$notary" ]; then
    xcrun stapler validate -q "$dmg"
    xcrun stapler validate -q "$app"
    spctl --assess --type open --context context:primary-signature --verbose=2 "$dmg" 2>&1 \
        | tee /dev/stderr | grep >/dev/null 'source=Notarized Developer ID'
    # As after a download: a quarantined copy dragged out of the disk image.
    ditto "$app" "$stage/Applications/Sparkling.app"
    xattr -w com.apple.quarantine "0081;$(printf %x "$(date +%s)");Safari;" "$stage/Applications/Sparkling.app"
    spctl --assess --type execute --verbose=2 "$stage/Applications/Sparkling.app" 2>&1 \
        | tee /dev/stderr | grep >/dev/null 'source=Notarized Developer ID'
fi
hdiutil detach -quiet "$mount"

cp "$dmg" "../$name.dmg"
cmp "$dmg" "../$name.dmg"
(cd .. && shasum -a 256 "$name.dmg" | tee "$name.dmg.sha256")
