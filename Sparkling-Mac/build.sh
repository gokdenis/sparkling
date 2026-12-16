#!/bin/bash
set -eu
cd "$(dirname "$0")"
app="Sparkling.app"
flags=()
if [ "${1:-}" = test ]; then
    app=".build/Sparkling Local Test.app"
    flags=(-DTEST)
fi
output="$app"
mkdir -p .build
stage=$(mktemp -d)
app="$stage/Sparkling.app"
bundle="$app/Contents"
mkdir -p "$bundle/MacOS" "$bundle/Resources"
mkdir "$stage/AppIcon.iconset"
swift -module-cache-path .build/sparkling-mac-cache Icon.swift "$stage/AppIcon.iconset" "$bundle/Resources/AppIcon.icns"
cp index.html "$bundle/Resources/"
mkdir "$bundle/Resources/core"
cp desktop.py tunnel.py fingerprint reader.py ../Sparkling/{labport,transfer,environments,storage,onboarding,session}.py "$bundle/Resources/core/"
mkdir "$bundle/Resources/core/profiles"
cp ../Sparkling/profiles/{notebook,python,science,pytorch}.json "$bundle/Resources/core/profiles/"
/usr/bin/python3 -B sample.py "$bundle/Resources/core/Sample"
cat > "$bundle/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<plist version="1.0"><dict>
<key>CFBundleIconFile</key><string>AppIcon</string>
<key>CFBundleName</key><string>Sparkling</string>
<key>CFBundleExecutable</key><string>Sparkling</string>
<key>CFBundleIdentifier</key><string>io.github.gokdenis.sparkling</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleShortVersionString</key><string>0.9.2</string>
<key>CFBundleVersion</key><string>9</string>
<key>NSHighResolutionCapable</key><true/>
</dict></plist>
PLIST
if [ ${#flags[@]} -gt 0 ]; then
    # A separate identity keeps the test app apart from an installed Sparkling.app.
    /usr/bin/sed -i '' 's/io.github.gokdenis.sparkling/io.github.gokdenis.sparkling.test/' "$bundle/Info.plist"
fi
swiftc -target arm64-apple-macosx13.0 -module-cache-path .build/sparkling-mac-cache ${flags[@]+"${flags[@]}"} main.swift LocalReader.swift SessionBridge.swift -o "$bundle/MacOS/Sparkling"
# SPARKLING_SIGN names a signing identity, for example "Developer ID Application: NAME (TEAM)".
# Without it the app is signed locally ("-") and runs only on this Mac without a warning.
# A real identity adds the hardened runtime and a secure timestamp, both required for notarization.
identity="${SPARKLING_SIGN:--}"
if [ "$identity" = "-" ]; then
    codesign --force --sign - "$app"
else
    codesign --force --options runtime --timestamp --sign "$identity" "$app"
fi
codesign --verify --deep --strict "$app"
ditto --norsrc "$app" "$output"
# Finder can attach folder metadata on iCloud Drive. Validate distributed files after extraction too.
codesign --verify --deep "$output"
