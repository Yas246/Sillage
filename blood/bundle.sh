#!/bin/bash
set -euo pipefail

cd "$(dirname "$0")"
root="$PWD"
export PATH="$HOME/.blood/bin:$PATH"

version="$(sed -n 's/^pub const VERSION: str = "\(.*\)"$/\1/p' core/types.blood)"
[ -n "$version" ] || { echo "version introuvable dans core/types.blood" >&2; exit 1; }

stage="$(mktemp -d "${TMPDIR:-/tmp}/flash-bundle.XXXXXX")"
trap 'rm -rf "$stage"' EXIT
trap 'exit 130' INT TERM

app="$stage/ZeDriver.app"
contents="$app/Contents"
mkdir -p "$contents/MacOS" "$contents/Helpers" "$contents/Resources/fonts" "$contents/Resources/icons"

bin="${FLASH_BIN:-}"
if [ -z "$bin" ]; then
    bin="$stage/zedriver"
    blood build app --release -o "$bin"
fi
cp "$bin" "$contents/MacOS/zedriver"
chmod 755 "$contents/MacOS/zedriver"
strip -x "$contents/MacOS/zedriver"

[ -x build/llama-server ] || ./llama.sh
cp build/llama-server "$contents/Helpers/llama-server"
cp build/llama.cpp-LICENSE "$contents/Resources/llama.cpp-LICENSE"

cp app/assets/fonts/* "$contents/Resources/fonts/"
cp app/assets/icons/tray-*.png "$contents/Resources/icons/"
cp app/assets/icons/icon.icns "$contents/Resources/icon.icns"

cat > "$contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>CFBundleName</key><string>ZeDriver</string>
    <key>CFBundleDisplayName</key><string>ZeDriver</string>
    <key>CFBundleIdentifier</key><string>com.zecreator.zedriver</string>
    <key>CFBundleExecutable</key><string>zedriver</string>
    <key>CFBundlePackageType</key><string>APPL</string>
    <key>CFBundleInfoDictionaryVersion</key><string>6.0</string>
    <key>CFBundleShortVersionString</key><string>$version</string>
    <key>CFBundleVersion</key><string>$version</string>
    <key>CFBundleIconFile</key><string>icon.icns</string>
    <key>LSApplicationCategoryType</key><string>public.app-category.productivity</string>
    <key>LSMinimumSystemVersion</key><string>15.0</string>
    <key>NSHighResolutionCapable</key><true/>
    <key>NSMicrophoneUsageDescription</key>
    <string>ZeDriver écoute ta voix pour l'écrire. L'audio reste sur ton Mac.</string>
    <key>NSBluetoothAlwaysUsageDescription</key>
    <string>ZeDriver allume ou coupe le Bluetooth quand tu le demandes.</string>
</dict>
</plist>
PLIST
plutil -lint -s "$contents/Info.plist"

hard=()
[ -z "${FLASH_SIGN:-}" ] || hard=(--options runtime --timestamp --entitlements app/flash.entitlements)
codesign --force --sign "${FLASH_SIGN:--}" ${hard[@]+"${hard[@]}"} --identifier com.zecreator.zedriver.llama "$contents/Helpers/llama-server"
codesign --force --sign "${FLASH_SIGN:--}" ${hard[@]+"${hard[@]}"} --identifier com.zecreator.zedriver "$app"
codesign --verify --strict "$app"

approve() {
    [ -n "${FLASH_NOTARY:-}" ] || return 0
    local said
    said="$(xcrun notarytool submit "$1" --keychain-profile "$FLASH_NOTARY" --wait --output-format json)"
    case "$said" in
        *'"status":"Accepted"'* | *'"status": "Accepted"'*) ;;
        *) echo "Apple refuse $1 : $said" >&2; exit 1 ;;
    esac
}

if [ -n "${FLASH_NOTARY:-}" ]; then
    [ -n "${FLASH_SIGN:-}" ] || { echo "FLASH_NOTARY demande aussi FLASH_SIGN" >&2; exit 1; }
    ditto -c -k --norsrc --keepParent "$app" "$stage/approve.zip"
    approve "$stage/approve.zip"
    xcrun stapler staple -q "$app"
    spctl --assess --type execute "$app"
fi

mkdir -p "$root/build"
zip="$root/build/ZeDriver-$version-mac.zip"
rm -f "$zip"
ditto -c -k --norsrc --keepParent "$app" "$zip"

dmg="$root/build/ZeDriver-$version-Mac.dmg"
mkdir "$stage/dmg"
mv "$app" "$stage/dmg/"
ln -s /Applications "$stage/dmg/Applications"
hdiutil create -quiet -ov -volname "ZeDriver" -srcfolder "$stage/dmg" -format UDZO "$dmg"
rm -rf "$stage/dmg"
if [ -n "${FLASH_SIGN:-}" ]; then
    codesign --force --sign "$FLASH_SIGN" --timestamp "$dmg"
    approve "$dmg"
    [ -z "${FLASH_NOTARY:-}" ] || xcrun stapler staple -q "$dmg"
fi

echo "$zip"
echo "$dmg"
